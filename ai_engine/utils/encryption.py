"""Fernet symmetric encryption for biometric face embeddings.

Encryption keys must remain exclusively on the backend server (.env) and must
never be exposed to the React/Electron renderer or stored in public repos.
"""

from __future__ import annotations

import base64
import json
from typing import Sequence

import numpy as np
from cryptography.fernet import Fernet, InvalidToken


class BiometricEncryptionError(RuntimeError):
    """Raised when biometric encryption/decryption fails or key is missing."""


class BiometricCipher:
    def __init__(self, key: str | None) -> None:
        if not key or "GENERATE_A_FERNET_KEY" in key:
            self._fernet: Fernet | None = None
        else:
            try:
                self._fernet = Fernet(key.encode("utf-8"))
            except Exception as exc:
                raise BiometricEncryptionError(
                    "Invalid BIOMETRIC_ENCRYPTION_KEY. Generate one with Fernet.generate_key()."
                ) from exc

    @property
    def is_configured(self) -> bool:
        return self._fernet is not None

    def encrypt_embedding(
        self,
        embedding: np.ndarray | Sequence[float],
        model_name: str,
        metadata: dict | None = None,
    ) -> bytes:
        if self._fernet is None:
            raise BiometricEncryptionError(
                "BIOMETRIC_ENCRYPTION_KEY is not configured. Refusing to persist unencrypted biometric data."
            )
        arr = np.asarray(embedding, dtype=np.float32)
        payload = {
            "model": model_name,
            "dim": int(arr.size),
            "dtype": "float32",
            "vector_b64": base64.b64encode(arr.tobytes()).decode("ascii"),
            "metadata": metadata or {},
        }
        return self._fernet.encrypt(json.dumps(payload).encode("utf-8"))

    def decrypt_embedding(self, token: bytes) -> tuple[np.ndarray, str, dict]:
        if self._fernet is None:
            raise BiometricEncryptionError("BIOMETRIC_ENCRYPTION_KEY is not configured.")
        try:
            raw = self._fernet.decrypt(token)
        except InvalidToken as exc:
            raise BiometricEncryptionError("Failed to decrypt biometric embedding (invalid key or tampered data).") from exc
        payload = json.loads(raw.decode("utf-8"))
        vec_bytes = base64.b64decode(payload["vector_b64"])
        arr = np.frombuffer(vec_bytes, dtype=np.float32).copy()
        return arr, str(payload.get("model", "unknown")), dict(payload.get("metadata") or {})
