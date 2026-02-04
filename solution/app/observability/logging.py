import logging
import json
import sys
from datetime import datetime
from uuid import uuid4
from typing import Any, Dict


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_record: Dict[str, Any] = {
            "timestamp": datetime.utcnow().isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
        }
        if hasattr(record, "extra"):
            log_record.update(record.extra)
        return json.dumps(log_record)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers = [handler]


class RequestLogger:
    def __init__(self, base_logger: logging.Logger, request_id: str):
        self.logger = base_logger
        self.request_id = request_id

    def log(self, message: str, **kwargs: Any) -> None: # or def info
        self.logger.info(message, extra={"extra": {"request_id": self.request_id, **kwargs}})

    def warning(self, message: str, **kwargs: Any) -> None:
        self.logger.warning(message, extra={"extra": {"request_id": self.request_id, **kwargs}})

    def error(self, message: str, **kwargs: Any) -> None:
        self.logger.error(message, extra={"extra": {"request_id": self.request_id, **kwargs}})

def generate_request_id() -> str:
    return str(uuid4())