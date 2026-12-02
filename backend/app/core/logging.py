"""Structured JSON logging with strict secret and prompt redaction."""

import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from app.core.errors import request_id_ctx

SENSITIVE_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "token",
        "token_hash",
        "invite_token",
        "alpha_invite_code",
        "authorization",
        "cookie",
        "set-cookie",
        "novalab_session",
        "api_key",
        "aitunnel_api_key",
        "session_secret",
        "seed_admin_password",
        "prompt",
        "content",
    }
)

_SECRET_VALUE_PATTERNS = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE),
    re.compile(r"(novalab_session=)[^;\s]+", re.IGNORECASE),
    re.compile(r"(inv_[A-Za-z0-9_\-]+)"),
    re.compile(r"(sk-[A-Za-z0-9_\-]+)"),
)


def _redact_string(value: str) -> str:
    """Mask known token/secret patterns inside string log values."""
    redacted = value
    for pattern in _SECRET_VALUE_PATTERNS:
        repl = (
            r"\1[REDACTED]"
            if pattern.groups == 1
            and "inv_" not in pattern.pattern
            and "sk-" not in pattern.pattern
            else "[REDACTED]"
        )
        redacted = pattern.sub(repl, redacted)
    return redacted


def sanitize_log_value(obj: Any) -> Any:
    """Recursively redact sensitive keys and token patterns."""
    if isinstance(obj, dict):
        sanitized: dict[str, Any] = {}
        sensitive_substrings = ("password", "secret", "api_key", "token", "cookie", "prompt")
        for k, v in obj.items():
            key_lower = str(k).lower()
            if key_lower in SENSITIVE_KEYS or any(
                s in key_lower for s in sensitive_substrings
            ):
                sanitized[k] = "[REDACTED]"
            else:
                sanitized[k] = sanitize_log_value(v)
        return sanitized
    if isinstance(obj, (list, tuple)):
        return [sanitize_log_value(item) for item in obj]
    if isinstance(obj, str):
        return _redact_string(obj)
    return obj


class RedactingFilter(logging.Filter):
    """Logging filter that strips sensitive fields from extra attributes and message."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _redact_string(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = sanitize_log_value(record.args)
            elif isinstance(record.args, tuple):
                record.args = tuple(sanitize_log_value(a) for a in record.args)
        extra_data = getattr(record, "extra_data", None)
        if isinstance(extra_data, dict):
            record.extra_data = sanitize_log_value(extra_data)
        return True


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON without leaking secrets."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        req_id = request_id_ctx.get()
        if req_id:
            payload["request_id"] = req_id
        extra_data = getattr(record, "extra_data", None)
        if isinstance(extra_data, dict):
            payload.update(sanitize_log_value(extra_data))
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with JSON formatter and redaction filter."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    handler.addFilter(RedactingFilter())
    root.handlers = [handler]
    for uvicorn_logger_name in ("uvicorn.access",):
        logging.getLogger(uvicorn_logger_name).disabled = True
