"""Application-level encryption for health data and saved chat messages
(Fernet: AES-128-CBC + HMAC-SHA256).

The plaintext embeds the owner (member or user id) and a record kind, and decryption checks
both, so a ciphertext copied onto another member's or user's row is rejected. Plaintext exists
only inside the request that needs it and is never logged.
"""

import hashlib
import hmac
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
        self._digest_key: bytes | None = None
        if key:
            try:
                self._fernet = Fernet(key)
                # A separate key for fingerprints, derived from the same secret.
                self._digest_key = hmac.new(
                    key.encode(), b"vaayora:digest:v1", hashlib.sha256
                ).digest()
            except (ValueError, TypeError):
                # Misconfigured key: health storage disabled, never crash. Name, never value.
                logger.warning("HEALTH_DATA_ENCRYPTION_KEY is not a valid Fernet key")
                self._fernet = None

    @property
    def available(self) -> bool:
        return self._fernet is not None

    def digest(self, label: str, data: bytes) -> str:
        """Keyed fingerprint (HMAC-SHA256): safe to store next to data it is derived from, since
        nobody without the key can test guesses against it."""
        if self._digest_key is None:
            raise HealthStorageUnavailable("Saved data can't be checked right now.")
        return hmac.new(
            self._digest_key, label.encode() + b"\x00" + data, hashlib.sha256
        ).hexdigest()

    def _require(self) -> Fernet:
        if self._fernet is None:
            raise HealthStorageUnavailable("Health details can't be saved right now.")
        return self._fernet

    def encrypt(
        self, member_id: UUID, conditions: list[str], flags: dict[str, bool] | None = None
    ) -> bytes:
        """One member's health details: conditions plus yes/no answers (e.g. reliever inhaler)."""
        record: dict[str, Any] = {"m": str(member_id), "c": sorted(conditions)}
        if flags:
            record["f"] = {k: bool(v) for k, v in sorted(flags.items()) if v}
        return self._require().encrypt(json.dumps(record).encode())

    def decrypt_health(self, member_id: UUID, token: bytes) -> tuple[list[str], dict[str, bool]]:
        try:
            data = json.loads(self._require().decrypt(bytes(token)))
        except (InvalidToken, ValueError) as exc:
            raise HealthStorageUnavailable("Health details can't be read right now.") from exc
        if not isinstance(data, dict) or data.get("m") != str(member_id):
            raise HealthStorageUnavailable("Health details can't be read right now.")
        flags = data.get("f")
        flags = {str(k): v is True for k, v in flags.items()} if isinstance(flags, dict) else {}
        return [str(c) for c in data.get("c", [])], flags

    def decrypt(self, member_id: UUID, token: bytes) -> list[str]:
        return self.decrypt_health(member_id, token)[0]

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
