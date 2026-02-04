from collections import defaultdict, deque
from typing import Dict, Deque
import statistics


class Metrics:
    def __init__(self, window_size: int = 1000) -> None:
        self.latencies: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=window_size))
        self.counters: Dict[str, int] = defaultdict(int)

    def record_latency(self, name: str, value_ms: float) -> None:
        self.latencies[name].append(value_ms)

    def increment(self, name: str, value: int = 1) -> None:
        self.counters[name] += value

    def snapshot(self) -> dict:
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

metrics = Metrics()
