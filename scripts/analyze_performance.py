import httpx
import statistics
import sys


def analyze():
    print("--- Final Production Performance Audit ---")
    try:
        # Pulling live snapshot from the orchestrator's /metrics endpoint
        resp = httpx.get("http://localhost:5000/metrics", timeout=5)
        stats = resp.json()

        counts = stats.get("counters", {})
        latencies = stats.get("latencies", {}).get("total_request_time", {})

        total = latencies.get("count", 0)
        if total == 0:
            print("No data found. Did the streamer run?")
            sys.exit(1)

        success_rate = (counts.get("success", 0) / total) * 100
        degraded_rate = (counts.get("degraded", 0) / total) * 100

        print(f"Total Transactions: {total}")
        print(f"Success Rate: {success_rate:.2f}%")
        print(f"Degraded Rate: {degraded_rate:.2f}%")
        print(f"Average Latency: {latencies.get('avg_ms'):.2f}ms")
        print(f"P95 Latency: {latencies.get('p95_ms'):.2f}ms")
        print(f"Max Latency: {latencies.get('max_ms'):.2f}ms")

        # Check for specific failure types
        if counts.get("member_cb_open", 0) > 0:
            print(f"ALERT: Member Service Circuit Breaker tripped {counts['member_cb_open']} times!")

        if counts.get("idempotency_timeout", 0) > 0:
            print(f"ALERT: Redis Idempotency timeouts detected!")

    except Exception as e:
        print(f"Analysis failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    analyze()