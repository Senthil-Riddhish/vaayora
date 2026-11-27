import logging

import pytest

from app.logging import MASK, RedactingFormatter, configure_logging


@pytest.mark.parametrize(
    "text",
    [
        "token Bearer abc.def.ghi-123",
        # Fake jwt.io sample token, used to prove redaction works.
        "jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmN",  # gitleaks:allow
        "key gsk_abcdefghijklmnop1234",
        "key sk-abcdefghijklmnop1234",
        "key sb_secret_abcdefghijklmnop",
        "key AIzaSyA1234567890abcdefg",
        "db postgresql://postgres.x:pw@host:5432/postgres",
    ],
)
def test_redacts_known_secret_formats(text: str) -> None:
    redacted = RedactingFormatter().redact(text)
    assert MASK in redacted
    assert text.split(" ", 1)[1] not in redacted


@pytest.mark.parametrize(
    "url",
    [
        "https://api.waqi.info/feed/delhi/?token=abc123xyz",
        "https://example.org/data?city=x&api_key=abc123xyz",
    ],
)
def test_redacts_keys_in_query_strings(url: str) -> None:
    redacted = RedactingFormatter().redact(url)
    assert "abc123xyz" not in redacted
    assert MASK in redacted


def test_ordinary_words_are_not_redacted() -> None:
    text = "skipping_cache_for_cell sb_publishable_key_name"
    assert RedactingFormatter().redact(text) == text


def test_redacts_configured_values() -> None:
    f = RedactingFormatter(["my-own-secret-value"])
    assert f.redact("value=my-own-secret-value!") == f"value={MASK}!"


def _record(msg: str, args: tuple[object, ...], exc_info: object = None) -> logging.LogRecord:
    return logging.LogRecord("x", logging.ERROR, __file__, 1, msg, args, exc_info)  # type: ignore[arg-type]


def test_formatter_masks_message_args() -> None:
    out = RedactingFormatter(["my-own-secret-value"]).format(
        _record("key=%s", ("my-own-secret-value",))
    )
    assert out.endswith(f"key={MASK}")


def test_formatter_masks_traceback() -> None:
    try:
        raise RuntimeError("GET https://x.test/?token=my-own-secret-value failed")
    except RuntimeError:
        import sys

        record = _record("Unhandled error", (), sys.exc_info())
    out = RedactingFormatter(["my-own-secret-value"]).format(record)
    assert "Traceback" in out
    assert "my-own-secret-value" not in out


def test_formatter_leaves_clean_messages_untouched() -> None:
    out = RedactingFormatter(["my-own-secret-value"]).format(_record("AQI %d", (312,)))
    assert out.endswith("AQI 312")


def test_configure_logging_covers_root_and_uvicorn() -> None:
    configure_logging(["my-own-secret-value"])
    for name in ("", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        assert isinstance(logger.handlers[0].formatter, RedactingFormatter)
    assert logging.getLogger("uvicorn.error").propagate is False
