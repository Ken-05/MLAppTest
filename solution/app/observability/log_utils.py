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
        # look for the nested dict created in RequestLogger
        if hasattr(record, "extra"):
            log_record.update(record.extra)

        # also look for direct attributes (in case Python flattens them)
        # if hasattr(record, "request_id"):
        #     log_record["request_id"] = record.request_id

        return json.dumps(log_record)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers = [handler]

    # Force specific loggers to use my settings and not skip the root
    # for logger_name in ["uvicorn", "uvicorn.error", "httpx", "my_app"]:
    #     l = logging.getLogger(logger_name)
    #     l.handlers = [handler]
    #     l.propagate = False  # Prevent double-logging


class RequestLogger:
    def __init__(self, base_logger: logging.Logger, request_id: str):
        self.logger = base_logger
        self.request_id = request_id

    def log(self, message: str, **kwargs: Any) -> None: #
        payload = {"request_id": self.request_id, **kwargs}
        self.logger.info(message, extra={"extra": payload})
        # self.logger.info(message, extra={"extra": {"request_id": self.request_id, **kwargs}})

    def warning(self, message: str, **kwargs: Any) -> None:
        payload = {"request_id": self.request_id, **kwargs}
        self.logger.warning(message, extra={"extra": payload})
        # self.logger.warning(message, extra={"extra": {"request_id": self.request_id, **kwargs}})

    def error(self, message: str, **kwargs: Any) -> None:
        payload = {"request_id": self.request_id, **kwargs}
        self.logger.error(message, extra={"extra": payload})
        # self.logger.error(message, extra={"extra": {"request_id": self.request_id, **kwargs}})

def generate_request_id() -> str:
    return str(uuid4())