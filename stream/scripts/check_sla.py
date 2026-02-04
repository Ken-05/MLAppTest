import httpx, sys


def check_sla(threshold_ms=100.0):
    try:
        resp = httpx.get("http://localhost:5000/metrics", timeout=60)
        resp.raise_for_status()
        metrics = resp.json()

        count = metrics["latencies"]["total_request_time"]["count"]
        avg = metrics["latencies"]["total_request_time"]["avg_ms"]
        p95 = metrics["latencies"]["total_request_time"]["p95_ms"]
        print(f"Count: {count} | Avg: {avg:.2f}ms | P95: {p95:.2f}ms")

        if p95 > threshold_ms:
            print(f"SLA VIOLATION: P95 is {p95}ms")
            sys.exit(1)
        print(f"SLA PASSED: P95 is {p95}ms")
    except Exception as e:
        print(f"SLA Check Failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    check_sla()


#
#
# import json
# import statistics
# import sys
#
# '''Service Level Agreements Test'''
# def check_sla(log_file="performance.log", threshold_ms=100.0):
#     latencies = []
#     try:
#         with open(log_file, "r") as f:
#             for line in f:
#                 try:
#                     data = json.loads(line)
#                     latencies.append(data["latencies"]["total"])
#                 except:
#                     continue
#
#         if not latencies:
#             print("Error: No performance logs found.")
#             sys.exit(1)
#
#         p95 = statistics.quantiles(latencies, n=20)[18]
#         avg = statistics.mean(latencies)
#
#         print(f"--- SLA Check ---")
#         print(f"P95 Latency: {p95:.2f} ms")
#         print(f"Average Latency: {avg:.2f} ms")
#         print(f"Threshold: {threshold_ms} ms")
#
#         if p95 > threshold_ms:
#             print(f"FAIL: P95 latency ({p95:.2f}ms) exceeded threshold!")
#             sys.exit(1)
#
#         print("PASS: System meets performance SLAs.")
#         sys.exit(0)
#
#     except FileNotFoundError:
#         print("Error: performance.log not found.")
#         sys.exit(1)
#
#
# if __name__ == "__main__":
#     check_sla()