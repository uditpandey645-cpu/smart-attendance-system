"""Modular face embedding generator and cosine-similarity matcher.

Never performs naive pixel comparison or fake recognition!
Supported established backends (selected via config or auto-detected):
  1. InsightFace (ArcFace / Buffalo_L)
  2. PyTorch FaceNet (`facenet-pytorch`, InceptionResnetV1 pretrained on VGGFace2)
  3. OpenCV SFace (`face_recognition_sface_2021dec.onnx` in ./models)

If no embedding model weights are installed yet, the engine reports
`is_ready=False` clearly and instructs the administrator to download a model.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ai_engine.face_detection.detector import DetectedFace
from ai_engine.utils.image_quality import crop_face

logger = logging.getLogger(__name__)


@dataclass
class RecognitionMatch:
    student_id: str | None
    similarity: float
    confidence: float
    is_known: bool
    bbox: tuple[int, int, int, int]
    model: str


def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    a = np.asarray(vec_a, dtype=np.float32).flatten()
    b = np.asarray(vec_b, dtype=np.float32).flatten()
    if a.size == 0 or b.size == 0 or a.size != b.size:
        return 0.0
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


class FaceRecognizer:
    """Extracts deep facial embeddings and matches them against registered profiles."""

    def __init__(
        self,
        backend: str = "auto",
        models_dir: str | Path = "./models",
        similarity_threshold: float = 0.45,
    ) -> None:
        self.requested_backend = backend.lower()
        self.models_dir = Path(models_dir)
        self.similarity_threshold = similarity_threshold
        self._backend_name = "unavailable"
        self._model_version = "none"
        self._dimension = 0
        self._sface: Any = None
        self._insight: Any = None
        self._facenet: Any = None
        self._torch: Any = None
        self._init_backend()

    @property
    def is_ready(self) -> bool:
        return self._backend_name != "unavailable"

    @property
    def backend_name(self) -> str:
        return self._backend_name

    @property
    def model_info(self) -> dict[str, Any]:
        return {
            "backend": self._backend_name,
            "model_version": self._model_version,
            "embedding_dimension": self._dimension,
            "is_ready": self.is_ready,
            "similarity_threshold": self.similarity_threshold,
            "models_dir": str(self.models_dir.resolve()),
        }

    def _init_backend(self) -> None:
        if self.requested_backend == "disabled":
            return

        order = (
            ["insightface", "facenet", "sface"]
            if self.requested_backend == "auto"
            else [self.requested_backend]
        )

        for candidate in order:
            if candidate == "insightface" and self._try_insightface():
                return
            if candidate == "facenet" and self._try_facenet():
                return
            if candidate == "sface" and self._try_sface():
                return

    def _try_insightface(self) -> bool:
        try:
            from insightface.app import FaceAnalysis  # type: ignore

            app = FaceAnalysis(name="buffalo_l", root=str(self.models_dir))
            app.prepare(ctx_id=-1, det_size=(640, 640))
            self._insight = app
            self._backend_name = "insightface"
            self._model_version = "buffalo_l_arcface"
            self._dimension = 512
            return True
        except Exception as exc:
            logger.debug("InsightFace unavailable: %s", exc)
            return False

    def _try_facenet(self) -> bool:
        try:
            import torch  # type: ignore
            from facenet_pytorch import InceptionResnetV1  # type: ignore

            model = InceptionResnetV1(pretrained="vggface2").eval()
            self._torch = torch
            self._facenet = model
            self._backend_name = "facenet"
            self._model_version = "inception_resnet_v1_vggface2"
            self._dimension = 512
            return True
        except Exception as exc:
            logger.debug("FaceNet unavailable: %s", exc)
            return False

    def _try_sface(self) -> bool:
        sface_path = self.models_dir / "face_recognition_sface_2021dec.onnx"
        if not sface_path.exists() or not hasattr(cv2, "FaceRecognizerSF"):
            return False
        try:
            self._sface = cv2.FaceRecognizerSF.create(str(sface_path), "")
            self._backend_name = "sface"
            self._model_version = "opencv_sface_2021dec"
            self._dimension = 128
            return True
        except Exception as exc:
            logger.warning("OpenCV SFace initialization failed: %s", exc)
            return False

    def extract_embedding(self, frame: np.ndarray, face: DetectedFace | None = None) -> np.ndarray | None:
        """Generate a normalized deep face embedding for one face image."""
        if not self.is_ready or frame is None or frame.size == 0:
            return None

        if self._backend_name == "sface" and self._sface is not None:
            if face is not None and face.landmarks is not None:
                # Reconstruct YuNet 15-element face row for alignment
                row = np.zeros((15,), dtype=np.float32)
                row[0:4] = np.array(face.bbox, dtype=np.float32)
                row[4:14] = face.landmarks.reshape(-1)
                row[14] = face.confidence
                aligned = self._sface.alignCrop(frame, row)
            else:
                aligned = cv2.resize(crop_face(frame, face.bbox) if face else frame, (112, 112))
            feat = self._sface.feature(aligned)
            vec = np.asarray(feat, dtype=np.float32).flatten()
            norm = np.linalg.norm(vec)
            return vec / norm if norm > 0 else vec

        if self._backend_name == "facenet" and self._facenet is not None and self._torch is not None:
            roi = crop_face(frame, face.bbox) if face else frame
            rgb = cv2.cvtColor(roi, cv2.COLOR_BGR2RGB)
            resized = cv2.resize(rgb, (160, 160)).astype(np.float32)
            tensor = (resized - 127.5) / 128.0
            tensor = np.transpose(tensor, (2, 0, 1))[None, ...]
            with self._torch.no_grad():
                out = self._facenet(self._torch.from_numpy(tensor)).cpu().numpy().flatten()
            vec = out.astype(np.float32)
            norm = np.linalg.norm(vec)
            return vec / norm if norm > 0 else vec

        if self._backend_name == "insightface" and self._insight is not None:
            roi = crop_face(frame, face.bbox, margin_ratio=0.25) if face else frame
            faces = self._insight.get(roi)
            if not faces:
                return None
            vec = np.asarray(faces[0].normed_embedding, dtype=np.float32).flatten()
            return vec

        return None

    def match_embedding(
        self,
        embedding: np.ndarray,
        gallery: dict[str, np.ndarray],
        threshold: float | None = None,
    ) -> tuple[str | None, float]:
        """Find best matching student UUID above similarity threshold. Never assigns unknowns."""
        cutoff = self.similarity_threshold if threshold is None else threshold
        best_id: str | None = None
        best_sim = -1.0

        for student_id, ref_vec in gallery.items():
            sim = cosine_similarity(embedding, ref_vec)
            if sim > best_sim:
                best_sim = sim
                best_id = student_id

        if best_id is not None and best_sim >= cutoff:
            return best_id, round(max(0.0, min(1.0, best_sim)), 4)
        return None, round(max(0.0, best_sim), 4)

    def recognize_faces(
        self,
        frame: np.ndarray,
        faces: list[DetectedFace],
        gallery: dict[str, np.ndarray],
        threshold: float | None = None,
    ) -> list[RecognitionMatch]:
        """Recognize detected faces with duplicate student prevention per frame."""
        matches: list[RecognitionMatch] = []
        seen_students: set[str] = set()

        for face in faces:
            emb = self.extract_embedding(frame, face)
            if emb is None:
                matches.append(
                    RecognitionMatch(
                        student_id=None,
                        similarity=0.0,
                        confidence=face.confidence,
                        is_known=False,
                        bbox=face.bbox,
                        model=self._model_version,
                    )
                )
                continue

            sid, sim = self.match_embedding(emb, gallery, threshold=threshold)
            # Duplicate detection prevention: do not double-assign the same student in a single frame
            if sid is not None and sid in seen_students:
                sid = None
            elif sid is not None:
                seen_students.add(sid)

            matches.append(
                RecognitionMatch(
                    student_id=sid,
                    similarity=sim,
                    confidence=round(float(sim if sid else face.confidence), 4),
                    is_known=sid is not None,
                    bbox=face.bbox,
                    model=self._model_version,
                )
            )
        return matches
