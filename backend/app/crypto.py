"""Application-level encryption for health data (Fernet: AES-128-CBC + HMAC-SHA256).

The plaintext embeds the member id, and decryption checks it, so a ciphertext copied onto
another member's row is rejected. Plaintext health data exists only inside the request that
needs it and is never logged.
"""

import json
import logging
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
