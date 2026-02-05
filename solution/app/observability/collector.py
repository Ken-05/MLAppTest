import time
import asyncio
import json
from datetime import datetime
from typing import Any, Dict, List, Optional
from contextlib import asynccontextmanager


class ObservabilityCollector:
    """
    Stages metrics, logs, and DLQ events in memory during a request's lifecycle.
    Prevents blocking the main transaction flow with multiple I/O calls.
    All events are dispatched to their respective sinks during the .flush() call.
    """
    def __init__(self, metrics, logger, redis, flush_registry: set):
        self.metrics = metrics
        self.logger = logger
        self.redis = redis
        self.flush_registry = flush_registry

        # Staging events before flushing
        self.metric_events: List[tuple] = []
        self.log_events: List[tuple] = []
        self.dlq_events: List[tuple] = []

        ## Track in-flight background tasks
        #self._pending_tasks: set[asyncio.Task] = set()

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
            if await asyncio.wait_for(idempotency_service.is_duplicate(member_id, txn_ts),
                                                 timeout=redis_timeout):
                self.increment("duplicates")
                return True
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

    def push_dlq(self, queue: str, payload: dict):
        """Queue a DLQ write to be run in background safely"""
        self.dlq_events.append((queue, json.dumps(payload)))

    # ---------------- Stage Timing ----------------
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
        """
        Dispatches all staged events.
        Note: DLQ pushes are wrapped in new asyncio tasks to ensure they
        don't block the response to the user.
        """
        task = asyncio.current_task()
        if task:
            # Register this task so the lifespan handler knows to wait
            # for it during app shutdown.
            self.flush_registry.add(task)

        try:
            # Emit Metrics: Processed synchronously within the flush task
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
                        # Observability should never crash the primary application logic.
                        # If the logger/metrics sink is down, there is no choice but to drop the event.
                        pass  # fallback: ignore

            # Emit Logs: Processed synchronously within the flush task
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

            # DLQs: These involve network I/O to Redis, so spawn
            # independent tasks to allow the flush to finish quickly.
            for queue, payload in self.dlq_events:
                # run DLQ writes in safe background coroutine
                dlq_task = asyncio.create_task(self._dlq_safe_push(queue, payload))
                self.flush_registry.add(dlq_task)
                dlq_task.add_done_callback(self.flush_registry.discard)

            # Clear buffers after flush
            self.metric_events.clear()
            self.log_events.clear()
            self.dlq_events.clear()

        finally:
            if task:
                self.flush_registry.discard(task)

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

    # # ---------------- Shutdown Drain ----------------
    # async def flush_all(self):
    #     """Wait for all in-flight flushes and DLQ pushes to complete."""
    #     if self._pending_tasks:
    #         await asyncio.gather(*self._pending_tasks, return_exceptions=True)