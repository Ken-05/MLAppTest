import httpx, sys

"""
CI/CD Gatekeeper: Validates system performance against defined Service Level Agreements (SLA).
Exits with code 1 if the cumulative P95 latency exceeds the maximum threshold.
"""
def check_sla(threshold_ms=100.0):
    try:
        resp = httpx.get("http://localhost:8080/metrics", timeout=60)
        resp.raise_for_status()
        metrics = resp.json()

        # Target stages
        stages = ["fetch_history", "feature_engineering", "prediction", "offer_assignment"]

        print(f"{'Stage':<20} | {'P95 (ms)':<10}")
        print("-" * 35)

        failed = False
        total_p95 = 0
        for stage in stages:
            p95 = metrics["latencies"][stage]["p95_ms"]
            print(f"{stage:20} | {p95:10.2f}")
            total_p95 += p95

        if total_p95 > threshold_ms:
            print(f" SLA VIOLATION: Pipeline P95 {total_p95:.2f}ms > threshold {threshold_ms}ms")
            failed = True

        if failed:
            sys.exit(1)

        print("\nSLA PASSED: All stages within limits.")
    except Exception as e:
        print(f"SLA Check Failed: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    check_sla()

