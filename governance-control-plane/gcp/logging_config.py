"""Structured (JSON-line) logging used throughout the control plane.

Every governance-relevant event is logged as a single JSON object on its own
line so logs are grep-able and machine-parseable, matching the "observable"
requirement without any third-party logging dependency.
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any


class JsonLineFormatter(logging.Formatter):
    """Render each log record as one JSON object per line."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        # Anything attached via `extra={"fields": {...}}` is merged in.
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(fields)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, sort_keys=True)


_CONFIGURED = False


def configure_logging(level: int = logging.INFO) -> None:
    """Install the JSON-line formatter on the root ``gcp`` logger once."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    handler = logging.StreamHandler(stream=sys.stderr)
    handler.setFormatter(JsonLineFormatter())
    root = logging.getLogger("gcp")
    root.setLevel(level)
    root.addHandler(handler)
    root.propagate = False
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the ``gcp`` namespace."""
    configure_logging()
    return logging.getLogger(f"gcp.{name}")


def log_event(logger: logging.Logger, event: str, **fields: Any) -> None:
    """Emit a structured event with arbitrary key/value fields."""
    logger.info(event, extra={"fields": fields})
