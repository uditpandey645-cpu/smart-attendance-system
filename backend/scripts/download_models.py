"""Download open-source OpenCV YuNet (detection) & SFace (recognition) ONNX models.

Usage (PowerShell):
  python backend/scripts/download_models.py
"""

from __future__ import annotations

import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
MODELS_DIR = ROOT_DIR / "models"

MODELS = {
    "face_detection_yunet_2023mar.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
    ),
    "face_recognition_sface_2021dec.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx"
    ),
}


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    for filename, url in MODELS.items():
        dest = MODELS_DIR / filename
        if dest.exists() and dest.stat().st_size > 10000:
            print(f"[SKIP] {filename} already present ({dest.stat().st_size:,} bytes)")
            continue
        print(f"[DOWNLOADING] {filename} ...")
        urllib.request.urlretrieve(url, dest)
        print(f"[OK] Saved {dest} ({dest.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
