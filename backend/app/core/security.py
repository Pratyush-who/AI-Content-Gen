"""Symmetric token encryption utilities for persisted OAuth credentials."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.errors import EchoError


class TokenCipher:
    """Encrypts and decrypts OAuth access/refresh tokens at rest using Fernet."""

    def __init__(self, key_material: str) -> None:
        if not key_material:
            raise EchoError(
                code="ENCRYPTION_KEY_MISSING",
                message="ECHO_TOKEN_ENCRYPTION_KEY must be configured to persist OAuth tokens.",
                status_code=500,
            )
        # Accept either a raw 32-byte urlsafe-base64 Fernet key or derive one via SHA-256.
        try:
            raw = key_material.encode("utf-8")
            Fernet(raw)
            fernet_key = raw
        except Exception:
            digest = hashlib.sha256(key_material.encode("utf-8")).digest()
            fernet_key = base64.urlsafe_b64encode(digest)
        self._fernet = Fernet(fernet_key)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise EchoError(
                code="TOKEN_DECRYPTION_FAILED",
                message="Stored OAuth token could not be decrypted.",
                status_code=500,
            ) from exc
