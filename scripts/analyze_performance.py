import httpx
import statistics
import sys

"""
Production Audit Tool: Generates a high-level summary of system health, 
latency distributions, and resilience triggers (Circuit Breakers/DLQs).
"""
def analyze():
    print("--- Final Production Performance Audit ---")
    try:
        # Pulling live snapshot from the orchestrator's /metrics endpoint
        resp = httpx.get("http://localhost:8080/metrics", timeout=5)
        stats = resp.json()

        stages = ["fetch_history", "feature_engineering", "prediction", "offer_assignment"]

        print(f"{'Stage':<20} | {'Count':<8} | {'Avg (ms)':<10} | {'P95 (ms)':<10}")
        print("-" * 55)

        for s in stages:
            count = stats["latencies"][s]["count"]
            avg = stats["latencies"][s]["avg_ms"]
            p95 = stats["latencies"][s]["p95_ms"]

            print(f"{s:20} | {count:8} | {avg:10.2f} | {p95:10.2f}")

        # Summary of reliability counters
        counts = stats.get("counters", {})
        print("\n--- Reliability Counters ---")
        print(f"Partial Data:                    {counts.get('partial_transaction_data', 0)}")
        print(f"Storage Fails:                   {counts.get('store_member_data_failed', 0)}")
        print(f"DLQ Fails:                       {counts.get('dlq_push_failed', 0)}")
        print(f"Redis Idempotency timeouts:      {counts.get('idempotency_timeout', 0)}")
        print(f"Member Circuit Breaker Open:     {counts.get('member_cb_open', 0)}")
        print(f"Offer Circuit Breaker Open:      {counts.get('offer_cb_open', 0)}")
        print(f"Prediction Circuit Breaker Open: {counts.get('prediction_cb_open', 0)}")


    except Exception as e:
        print(f"Analysis failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    analyze()