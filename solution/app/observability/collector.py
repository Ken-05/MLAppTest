import time
import asyncio
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

class ObservabilityCollector:
    def __init__(self, metrics, logger, redis):
        self.metrics = metrics
        self.logger = logger
        self.redis = redis

        # Staging events before flushing
        self.metric_events: List[tuple] = []
        self.log_events: List[tuple] = []
        self.dlq_events: List[tuple] = []

    # ---------------- Metrics ----------------
    def record_latency(self, name: str, value_ms: float):
        self.metric_events.append(("latency", name, value_ms))

    def increment(self, name: str, value: int = 1):
        self.metric_events.append(("increment", name, value))

    # ---------------- Logging ----------------
    def log_info(self, event: str, **payload):
        self.log_events.append(("info", event, payload))

    def log_warning(self, event: str, **payload):
        self.log_events.append(("warning", event, payload))

    def log_error(self, event: str, **payload):
        self.log_events.append(("error", event, payload))

    # --- Idempotency check ---
    async def check_idempotency(self, idempotency_service, member_id: str, txn_ts: str, redis_timeout: float):
        try:
            if txn_ts and await asyncio.wait_for(idempotency_service.is_duplicate(member_id, txn_ts),
                                                 timeout=redis_timeout):
                self.increment("duplicates")
                return True
            if txn_ts:
                await asyncio.wait_for(idempotency_service.mark_seen(member_id, txn_ts), timeout=redis_timeout)
            return False
        except asyncio.TimeoutError as e:
            self.increment("idempotency_timeout")
            self.log_error("idempotency_timeout", error=str(e), memberId=member_id)
            return None
        except Exception as e:
            self.increment("idempotency_errors")
            self.log_error("idempotency_failed", error=str(e), memberId=member_id)
            return None

    # ---------------- Partial Data Warnings ----------------
    def warn_partial_transaction(self, txn):
        missing_fields = [k for k, v in txn.dict().items() if v is None]
        if missing_fields:
            self.increment("partial_transaction_data")
            self.log_warning(
                "partial_transaction_data",
                memberId=txn.memberId,
                missing_fields=missing_fields,
                payload=txn.dict(),
            )

    # ---------------- DLQ ----------------
    def build_dlq_payload(self, stage: str, txn, features: Optional[Any], error: str) -> dict:
        return {
            "stage": stage,
            "error": error,
            "data": txn.dict(),
            "features": features.dict() if features else None,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }

    async def push_dlq(self, queue: str, payload: dict):
        """Queue a DLQ write to be run in background safely"""
        self.dlq_events.append((queue, json.dumps(payload)))

    # ---------------- Stage Timing ----------------
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def time_stage(self, stage_name: str):
        start = asyncio.get_event_loop().time()
        try:
            yield
        finally:
            elapsed_ms = (asyncio.get_event_loop().time() - start) * 1000
            self.record_latency(stage_name, elapsed_ms)

    # ---------------- Flush ----------------
    async def flush(self):
        """Flush all metrics, logs, and DLQ events safely in background"""
        # --- Metrics ---
        for kind, name, value in self.metric_events:
            try:
                if kind == "latency":
                    self.metrics.record_latency(name, value)
                elif kind == "increment":
                    self.metrics.increment(name, value)
            except Exception as e:
                try:
                    self.metrics.increment("metrics_emit_failed")
                    self.logger.error("metrics_emit_failed", metric=name, error=str(e))
                except Exception:
                    pass  # fallback: ignore

        # --- Logs ---
        for level, event, payload in self.log_events:
            try:
                if level == "info":
                    self.logger.log(event, **payload)
                elif level == "warning":
                    self.logger.warning(event, **payload)
                elif level == "error":
                    self.logger.error(event, **payload)
            except Exception as e:
                try:
                    self.metrics.increment("log_emit_failed")
                    self.logger.error("log_emit_failed", event=event, error=str(e))
                except Exception:
                    pass

        # --- DLQs ---
        for queue, payload in self.dlq_events:
            # run DLQ writes in safe background coroutine
            asyncio.create_task(self._dlq_safe_push(queue, payload))

        # Clear after flush
        self.metric_events.clear()
        self.log_events.clear()
        self.dlq_events.clear()

    async def _dlq_safe_push(self, queue: str, payload: str):
        """Internal safe DLQ push that is used when flush background task."""
        try:
            await self.redis.lpush(queue, payload)
        except Exception as e:
            try:
                self.metrics.increment("dlq_push_failed")
                self.logger.error("dlq_push_failed", queue=queue, error=str(e))
            except Exception:
                pass
