"""Application-level encryption for health data and saved chat messages
(Fernet: AES-128-CBC + HMAC-SHA256).

The plaintext embeds the owner (member or user id) and a record kind, and decryption checks
both, so a ciphertext copied onto another member's or user's row is rejected. Plaintext exists
only inside the request that needs it and is never logged.
"""

import json
import logging
from typing import Any
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken

from app.errors import AppError

logger = logging.getLogger(__name__)


class HealthStorageUnavailable(AppError):
    status_code = 503
    code = "health_storage_unavailable"


class HealthCipher:
    def __init__(self, key: str | None) -> None:
        self._fernet: Fernet | None = None
        if key:
            try:
                self._fernet = Fernet(key)
            except (ValueError, TypeError):
                # Misconfigured key: health storage disabled, never crash. Name, never value.
                logger.warning("HEALTH_DATA_ENCRYPTION_KEY is not a valid Fernet key")
                self._fernet = None

    @property
    def available(self) -> bool:
        return self._fernet is not None

    def _require(self) -> Fernet:
        if self._fernet is None:
            raise HealthStorageUnavailable("Health details can't be saved right now.")
        return self._fernet

    def encrypt(self, member_id: UUID, conditions: list[str]) -> bytes:
        payload = json.dumps({"m": str(member_id), "c": sorted(conditions)}).encode()
        return self._require().encrypt(payload)

    def decrypt(self, member_id: UUID, token: bytes) -> list[str]:
        try:
            data = json.loads(self._require().decrypt(bytes(token)))
        except (InvalidToken, ValueError) as exc:
            raise HealthStorageUnavailable("Health details can't be read right now.") from exc
        if data.get("m") != str(member_id):
            raise HealthStorageUnavailable("Health details can't be read right now.")
        return [str(c) for c in data.get("c", [])]

    def encrypt_record(self, kind: str, owner: UUID, payload: dict[str, Any]) -> bytes:
        """Encrypt a JSON record bound to its kind (e.g. "chat") and owner id."""
        data = json.dumps({"k": kind, "o": str(owner), "p": payload}, ensure_ascii=False)
        return self._require().encrypt(data.encode())

    def decrypt_record(self, kind: str, owner: UUID, token: bytes) -> dict[str, Any]:
        try:
            data = json.loads(self._require().decrypt(bytes(token)))
        except (InvalidToken, ValueError) as exc:
            raise HealthStorageUnavailable("Saved data can't be read right now.") from exc
        if (
            data.get("k") != kind
            or data.get("o") != str(owner)
            or not isinstance(data.get("p"), dict)
        ):
            raise HealthStorageUnavailable("Saved data can't be read right now.")
        payload: dict[str, Any] = data["p"]
        return payload
