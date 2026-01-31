import time
from collections import defaultdict
from typing import Dict, List


class Metrics:
    def __init__(self) -> None:
        self.latencies: Dict[str, List[float]] = defaultdict(list)
        self.counters: Dict[str, int] = defaultdict(int)

    def record_latency(self, name: str, value_ms: float) -> None:
        self.latencies[name].append(value_ms)

    def increment(self, name: str, value: int = 1) -> None:
        self.counters[name] += value

    def snapshot(self) -> dict:
        return {
            "latencies": {
                k: {"count": len(v), "avg_ms": sum(v) / len(v) if v else 0}
                for k, v in self.latencies.items()
            },
            "counters": dict(self.counters),
        }

metrics = Metrics()