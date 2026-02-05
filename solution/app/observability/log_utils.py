import logging
import json
import sys
from datetime import datetime
from uuid import uuid4
from typing import Any, Dict


class JsonFormatter(logging.Formatter):
    """
    Transforms standard LogRecords into JSON strings.
    Example output:
    {"timestamp": "2023-10-27T10:00:00", "level": "INFO", "message": "User logged in", "request_id": "..."}
    """
    def format(self, record: logging.LogRecord) -> str:
        log_record: Dict[str, Any] = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        # Extract the custom dictionary passed via 'extra={"extra": ...}'
        # to keep custom fields (like request_id) separate from Python's internal log fields.
        if hasattr(record, "extra"):
            log_record.update(record.extra)

        return json.dumps(log_record)


def setup_logging(level: str = "INFO") -> None:
    """Configures the root logger to output JSON to stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers = [handler]


class RequestLogger:
    """
    A wrapper that automatically injects a request_id into every log message.
    Used within a single request lifecycle for traceability.
    """
    def __init__(self, base_logger: logging.Logger, request_id: str):
        self.logger = base_logger
        self.request_id = request_id

    def log(self, message: str, **kwargs: Any) -> None: #
        payload = {"request_id": self.request_id, **kwargs}
        self.logger.info(message, extra={"extra": payload})

    def warning(self, message: str, **kwargs: Any) -> None:
        payload = {"request_id": self.request_id, **kwargs}
        self.logger.warning(message, extra={"extra": payload})

    def error(self, message: str, **kwargs: Any) -> None:
        payload = {"request_id": self.request_id, **kwargs}
        self.logger.error(message, extra={"extra": payload})

def generate_request_id() -> str:
    """Generates a unique trace ID for a new incoming request."""
    return str(uuid4())