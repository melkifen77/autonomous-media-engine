"""Structured JSON logging configuration for the Autonomous Media Engine.

Designed for long-running Mac Mini production use. Outputs JSON-structured
log lines that are easy to parse, grep, and stream to log aggregators
(Papertrail, Logtail, etc.) without any additional tooling.

Usage
-----
Call ``setup_logging()`` once at application startup (in main.py lifespan).

Log format
----------
Each line is a JSON object with at minimum:
    {
      "timestamp": "2026-03-11T14:23:01.123Z",
      "level": "INFO",
      "logger": "app.api.media",
      "message": "...",
      "service": "ame-backend"
    }

Additional context fields (exc_info, stack_info, etc.) are merged in when present.
"""

from __future__ import annotations

import json
import logging
import sys
import traceback
from datetime import datetime, timezone


_SERVICE_NAME = "ame-backend"


class JSONFormatter(logging.Formatter):
    """Formats log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        log_obj: dict = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "service": _SERVICE_NAME,
        }

        if record.exc_info:
            log_obj["exception"] = self.formatException(record.exc_info)

        if record.stack_info:
            log_obj["stack_info"] = self.formatStack(record.stack_info)

        # Merge any extra fields attached to the record
        skip_fields = {
            "name", "msg", "args", "created", "filename", "funcName",
            "levelname", "levelno", "lineno", "module", "msecs",
            "pathname", "process", "processName", "relativeCreated",
            "thread", "threadName", "exc_info", "exc_text", "stack_info",
            "message",
        }
        for key, value in record.__dict__.items():
            if key not in skip_fields and not key.startswith("_"):
                try:
                    json.dumps(value)
                    log_obj[key] = value
                except (TypeError, ValueError):
                    log_obj[key] = str(value)

        return json.dumps(log_obj, ensure_ascii=False)


def setup_logging(level: str = "INFO") -> None:
    """Configure the root logger with JSON output to stdout.

    Call this once during application startup (lifespan).

    Args:
        level: Log level string ("DEBUG", "INFO", "WARNING", "ERROR").
               Override via LOG_LEVEL environment variable.
    """
    import os  # noqa: PLC0415

    resolved_level = getattr(logging, os.environ.get("LOG_LEVEL", level).upper(), logging.INFO)

    formatter = JSONFormatter()

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)
    handler.setLevel(resolved_level)

    root = logging.getLogger()
    root.setLevel(resolved_level)

    # Remove any existing handlers (prevents duplicate logs in reload scenarios)
    root.handlers.clear()
    root.addHandler(handler)

    # Suppress noisy third-party loggers in production
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)

    logging.getLogger(__name__).info(
        "Logging initialised",
        extra={"log_level": logging.getLevelName(resolved_level)},
    )
