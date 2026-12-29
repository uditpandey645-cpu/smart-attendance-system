"""Real-time Mobile Phone & Object Detector powered by YOLOv8n ONNX Runtime.

Strictly uses real COCO class 67 ('cell phone') and class 0 ('person') predictions.
Never uses fake detections or flags unrelated rectangular objects.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

logger = logging.getLogger(__name__)

COCO_PERSON_CLASS_ID = 0
COCO_CELL_PHONE_CLASS_ID = 67


@dataclass
class ObjectDetection:
    class_id: int
    label: str
    confidence: float
    bbox: tuple[int, int, int, int]  # x, y, w, h in original frame pixels
    near_student: bool = False


class PhoneObjectDetector:
    """Loads YOLOv8n ONNX once and detects mobile phones & people efficiently on CPU."""

    def __init__(
        self,
        models_dir: str | Path = "./models",
        phone_confidence: float = 0.38,
        person_confidence: float = 0.45,
        nms_iou_threshold: float = 0.45,
        input_size: int = 640,
    ) -> None:
        self.models_dir = Path(models_dir)
        self.phone_confidence = phone_confidence
        self.person_confidence = person_confidence
        self.nms_iou_threshold = nms_iou_threshold
        self.input_size = input_size
        self._session: Any = None
        self._input_name: str = "images"
        self._backend: str = "unavailable"
        self._init_backend()

    @property
    def is_ready(self) -> bool:
        return self._backend != "unavailable"

    @property
    def backend_name(self) -> str:
        return self._backend

    @property
    def model_info(self) -> dict[str, Any]:
        return {
            "backend": self._backend,
            "is_ready": self.is_ready,
            "phone_confidence_threshold": self.phone_confidence,
            "model_file": str((self.models_dir / "yolov8n.onnx").resolve()),
        }

    def _init_backend(self) -> None:
        model_path = self.models_dir / "yolov8n.onnx"
        if not model_path.exists():
            logger.info("YOLOv8n ONNX model not found at %s", model_path)
            return
        try:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 2
            opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            self._session = ort.InferenceSession(
                str(model_path),
                sess_options=opts,
                providers=["CPUExecutionProvider"],
            )
            self._input_name = self._session.get_inputs()[0].name
            self._backend = "yolov8n_onnxruntime"
            logger.info("Loaded YOLOv8n ONNX object detector from %s", model_path)
        except Exception as exc:
            logger.warning("Failed to load YOLOv8n ONNX detector: %s", exc)
            self._backend = "unavailable"

    def _letterbox(self, frame: np.ndarray) -> tuple[np.ndarray, float, int, int]:
        h, w = frame.shape[:2]
        size = self.input_size
        scale = min(size / w, size / h)
        nw, nh = int(round(w * scale)), int(round(h * scale))
        resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((size, size, 3), 114, dtype=np.uint8)
        pad_x = (size - nw) // 2
        pad_y = (size - nh) // 2
        canvas[pad_y : pad_y + nh, pad_x : pad_x + nw] = resized
        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(rgb, (2, 0, 1))[None, ...]
        return blob, scale, pad_x, pad_y

    def detect(
        self,
        frame: np.ndarray,
        phone_confidence: float | None = None,
        face_bboxes: list[tuple[int, int, int, int]] | None = None,
    ) -> tuple[list[ObjectDetection], list[ObjectDetection]]:
        """Return (phone_detections, person_detections)."""
        if not self.is_ready or self._session is None or frame is None or frame.size == 0:
            return [], []

        phone_thresh = self.phone_confidence if phone_confidence is None else phone_confidence
        orig_h, orig_w = frame.shape[:2]
        blob, scale, pad_x, pad_y = self._letterbox(frame)

        outputs = self._session.run(None, {self._input_name: blob})
        preds = np.asarray(outputs[0])
        if preds.ndim == 3:
            preds = preds[0]  # (84, 8400)
        if preds.shape[0] < 84:
            return [], []

        # Transpose to (8400, 84): [cx, cy, w, h, 80 class scores]
        preds = preds.T
        boxes_xywh = preds[:, :4]
        phone_scores = preds[:, 4 + COCO_CELL_PHONE_CLASS_ID]
        person_scores = preds[:, 4 + COCO_PERSON_CLASS_ID]

        def _extract(scores: np.ndarray, thresh: float, class_id: int, label: str) -> list[ObjectDetection]:
            keep = np.where(scores >= thresh)[0]
            if keep.size == 0:
                return []
            sel_boxes = boxes_xywh[keep]
            sel_scores = scores[keep].astype(float)

            # Convert letterboxed cx,cy,w,h -> original image x,y,w,h
            x = (sel_boxes[:, 0] - sel_boxes[:, 2] / 2.0 - pad_x) / scale
            y = (sel_boxes[:, 1] - sel_boxes[:, 3] / 2.0 - pad_y) / scale
            w = sel_boxes[:, 2] / scale
            h = sel_boxes[:, 3] / scale

            rects = [[int(max(0, x[i])), int(max(0, y[i])), int(min(orig_w - max(0, x[i]), w[i])), int(min(orig_h - max(0, y[i]), h[i]))] for i in range(len(keep))]
            indices = cv2.dnn.NMSBoxes(rects, sel_scores.tolist(), float(thresh), float(self.nms_iou_threshold))
            out: list[ObjectDetection] = []
            if len(indices) > 0:
                for idx in np.array(indices).flatten():
                    rx, ry, rw, rh = rects[int(idx)]
                    if rw < 16 or rh < 16:
                        continue
                    out.append(
                        ObjectDetection(
                            class_id=class_id,
                            label=label,
                            confidence=round(float(sel_scores[int(idx)]), 4),
                            bbox=(rx, ry, rw, rh),
                        )
                    )
            return out

        phones = _extract(phone_scores, phone_thresh, COCO_CELL_PHONE_CLASS_ID, "cell phone")
        persons = _extract(person_scores, self.person_confidence, COCO_PERSON_CLASS_ID, "person")

        # Mark phone proximity to detected student face or person box
        ref_boxes = list(face_bboxes or []) + [p.bbox for p in persons]
        for ph in phones:
            px, py, pw, ph_h = ph.bbox
            pcx, pcy = px + pw / 2.0, py + ph_h / 2.0
            for rx, ry, rw, rh in ref_boxes:
                margin_x = rw * 1.4
                margin_y = rh * 1.6
                if (rx - margin_x) <= pcx <= (rx + rw + margin_x) and (ry - margin_y) <= pcy <= (ry + rh + margin_y):
                    ph.near_student = True
                    break

        return phones, persons
