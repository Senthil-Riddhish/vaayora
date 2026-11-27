"""Logging setup with secret redaction.

Redaction happens in `RedactingFormatter.format()`, i.e. on the final output string, so it
covers the message, exception tracebacks (`exc_info`) and stack info. The same handler is
installed on the root logger and on uvicorn's loggers (which do not propagate to root).
Access logs drop query strings (they carry coordinates and search text).
"""

import logging
import re
from collections.abc import Iterable

MASK = "[REDACTED]"

_PATTERNS = [
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+"),
    re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),  # JWT
    re.compile(r"\b(?:sk-|sk_|gsk_|sb_secret_|AIza)[A-Za-z0-9_-]{12,}"),
    re.compile(r"postgres(?:ql)?://[^\s'\"]+"),
    re.compile(r"(?i)([?&](?:token|key|api_key|apikey|map_key)=)[^&\s'\"]+"),
]

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


class Redactor:
    def __init__(self, secrets: Iterable[str] = ()) -> None:
        self._secrets = sorted({s for s in secrets if s}, key=len, reverse=True)

    def redact(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, MASK)
        for pattern in _PATTERNS:
            text = pattern.sub(
                lambda m: (m.group(1) if m.re.groups else "") + MASK,
                text,
            )
        return text


class RedactingFormatter(logging.Formatter):
    """Formats normally, then masks secrets anywhere in the output (incl. tracebacks)."""

    def __init__(self, secrets: Iterable[str] = (), fmt: str = _FORMAT) -> None:
        super().__init__(fmt)
        self.redactor = Redactor(secrets)

    def redact(self, text: str) -> str:
        return self.redactor.redact(text)

    def format(self, record: logging.LogRecord) -> str:
        return self.redact(super().format(record))


class DropQueryStringFilter(logging.Filter):
    """Access logs keep method, path and status but never the query string: it carries
    coordinates (privacy rule: exact locations are never logged) and search text."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], args[2].split("?", 1)[0], *args[3:])
        return True


def configure_logging(secrets: Iterable[str], level: int = logging.INFO) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(RedactingFormatter(secrets))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in _UVICORN_LOGGERS:
        uv_logger = logging.getLogger(name)
        uv_logger.handlers = [handler]
        uv_logger.propagate = False
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, DropQueryStringFilter) for f in access.filters):
        access.addFilter(DropQueryStringFilter())
    # httpx logs every outbound URL at INFO (incl. search text); keep only warnings.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
