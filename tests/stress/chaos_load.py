from locust import HttpUser, task, between
import random
import string

"""Does the system crash under pressure, and with ridiculous bad data"""
class ChaosUser(HttpUser):
    wait_time = between(0.1, 0.8)  # Max speed

    @task
    def stream_and_fail(self):
        # Chaos probabilities
        p = random.random()

        uid = f"user_{random.randint(1, 100)}"
        txn_ts = "2026-02-03T12:00:00Z"

        # 10% duplicate IDs
        if p < 0.10:
            uid = "user_duplicate"

        # Base payload
        payload = {
            "memberId": uid,
            "lastTransactionUtcTs": txn_ts,
            "lastTransactionPointsBought": 100,
            "lastTransactionType": "BUY",
        }

        # 10% missing fields (partial data)
        if 0.10 <= p < 0.20:
            payload["lastTransactionPointsBought"] = None

        # 5% massive payloads
        if 0.20 <= p < 0.25:
            payload["extraData"] = {
                "blob": "".join(random.choices(string.ascii_letters, k=500_000))
            }

        # 5% invalid transaction type
        if 0.25 <= p < 0.30:
            payload["lastTransactionType"] = "INVALID"

        with self.client.post("/process-transaction", json=payload, catch_response=True) as resp:
            if resp.status_code == 200:
                body = resp.json()
                # Must never crash and must return structured response
                if "offer" in body or body.get("status") == "DEGRADED":
                    resp.success()
                else:
                    resp.failure(f"Unexpected 200 payload: {body}")
            elif resp.status_code == 422:
                # Expected for invalid or partial data
                resp.success()
            else:
                resp.failure(f"SERVER CRASH: {resp.status_code}")
