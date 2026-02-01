import json
import statistics


def analyze_logs(log_file="performance.log"):
    latencies = []
    success_count = 0
    degraded_count = 0

    print("--- Performance Analysis Report ---")
    try:
        with open(log_file, "r") as f:
            for line in f:
                try:
                    data = json.loads(line)
                    latencies.append(data["latencies"]["total"])
                    if data["status"] == "success":
                        success_count += 1
                    else:
                        degraded_count += 1
                except (json.JSONDecodeError, KeyError):
                    continue

        if not latencies:
            print("No valid logs found.")
            return

        print(f"Total Requests Processed: {len(latencies)}")
        print(f"Success Rate: {(success_count / len(latencies)) * 100:.2f}%")
        print(f"Degraded Rate (Fallbacks): {(degraded_count / len(latencies)) * 100:.2f}%")
        print(f"Average Latency: {statistics.mean(latencies):.2f} ms")
        print(f"P95 Latency (95th Percentile): {statistics.quantiles(latencies, n=20)[18]:.2f} ms")
        print(f"Max Latency: {max(latencies):.2f} ms")
        print("--------------------------------------")

    except FileNotFoundError:
        print(f"Log file {log_file} not found. Ensure the orchestrator is running and logging to file.")


if __name__ == "__main__":
    analyze_logs()