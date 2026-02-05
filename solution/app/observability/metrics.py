from collections import defaultdict, deque
from typing import Dict, Deque
import statistics

"""
In-memory metrics collection and statistical snapshotting.
Tracks transaction latencies and counters using a rolling window (deque) 
to maintain a constant memory footprint per process.
"""
class Metrics:
    def __init__(self, window_size: int = 1000) -> None:
        # deque(maxlen=X) keeps the last X samples in memory,
        # providing a rolling window and preventing memory exhaustion.
        self.latencies: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=window_size))
        self.counters: Dict[str, int] = defaultdict(int)

    def record_latency(self, name: str, value_ms: float) -> None:
        self.latencies[name].append(value_ms)

    def increment(self, name: str, value: int = 1) -> None:
        self.counters[name] += value

    def snapshot(self) -> dict:
        """
        Calculates a statistical summary of the current metrics window.
        Returns a dictionary suitable for JSON serialization (e.g., /metrics endpoint).
        """
        snapshot = {"latencies": {}, "counters": dict(self.counters)}
        for name, values in self.latencies.items():
            if values:
                snapshot["latencies"][name] = {
                    "count": len(values),
                    "avg_ms": sum(values) / len(values),
                    "p95_ms": statistics.quantiles(values, n=20)[18] if len(values) >= 20 else max(values),
                    "max_ms": max(values),
                }
        return snapshot

# Global singleton for the process
metrics = Metrics()
