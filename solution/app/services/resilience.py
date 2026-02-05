import time
import random
import asyncio
from enum import Enum
from typing import Callable, Awaitable, Any

"""
Resilience patterns for external service communication.
Includes a 
    Circuit Breaker to prevent cascading failures, 
    Concurrency Limiter (Semaphore) to manage outgoing request pressure.
"""

class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"

class CircuitBreaker:
    """
    State machine that monitors service health.
    Transitions: CLOSED -> OPEN (on failures) -> HALF_OPEN (after cooldown) -> CLOSED (on success).
    """
    def __init__(self, failure_threshold: int = 5, recovery_time: int = 30):
        self.failure_threshold = failure_threshold
        self.recovery_time = recovery_time
        self.failure_count = 0
        self.state = CircuitState.CLOSED  # closed, open, half_open
        self.last_failure_time = 0.0
        self._lock = asyncio.Lock()  # protects half-open transition

    async def allow_request(self) -> bool:
        async with self._lock:
            if self.state == CircuitState.OPEN:
                if time.time() - self.last_failure_time >= self.recovery_time:
                    self.state = CircuitState.HALF_OPEN
                    return True
                return False
            elif self.state == CircuitState.HALF_OPEN:
                # Let 20% of traffic through to "test" the service
                return random.random() < 0.20
            return True

    def record_success(self) -> None:
        self.failure_count = 0
        self.state = CircuitState.CLOSED

    def record_failure(self) -> None:
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN


class ConcurrencyLimiter:
    """
    Limits the number of concurrent outgoing requests using an asyncio Semaphore.
    Prevents the application from exhausting file descriptors or overwhelming targets.
    """
    def __init__(self, limit: int):
        self.semaphore = asyncio.Semaphore(limit)

    async def run(self, coro: Callable[..., Awaitable[Any]], *args, **kwargs) -> Any:
        async with self.semaphore:
            return await coro(*args, **kwargs)
