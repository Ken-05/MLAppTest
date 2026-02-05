import pytest
import httpx
import asyncio
import uuid
import redis.asyncio as aioredis
from solution.app.config import settings
from solution.app.schemas import ResponseStatus


"""
End-to-End (E2E) Test Suite.
Verifies the complete lifecycle of a transaction across the Processor, 
Redis (Idempotency/Pending), and the downstream Member Data Service.
"""

@pytest.mark.asyncio
async def test_e2e_with_redis_cleanup_no_ts():
    """
    Scenario: User submits a transaction without a timestamp.
    Verifies:
    1. System handles 'UNRECORDED' timestamp gracefully.
    2. Idempotency key is set.
    3. The background task successfully clears the PendingTracker after processing.
    """
    async with httpx.AsyncClient(base_url="http://localhost:8080") as client:
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.flushdb()
        mid = "user1_e2e_audit"

        resp = await client.post("/process-transaction", json={"memberId": mid, "lastTransactionPointsBought": 10})
        # if resp.status_code != 200:
        #     print(f"ERROR BODY: {resp.text}")
        assert resp.status_code == 200


        # Verify Idempotency exists immediately
        assert await r.exists(f"seen:{mid}:UNRECORDED")  # Assuming no TS sent

        # Verify background cleanup
        await asyncio.sleep(1.0)
        pending = await r.lrange(f"pending:{mid}", 0, -1)
        assert len(pending) == 0, "Background task failed to clean PendingTracker"

        # Verify that an offer gets returned no matter what happens
        data = resp.json()
        assert "offer" in data
        assert data["memberId"] == mid
        await r.flushdb()
        await r.close()


@pytest.mark.asyncio
async def test_e2e_and_side_effects():
    """
    Scenario: Standard transaction with full payload.
    Verifies immediate vs. eventual side effects:
    - Immediate: Idempotency key exists in Redis upon response.
    - Eventual: Background worker removes the transaction from the 'pending' list.
    """
    async with httpx.AsyncClient(base_url="http://localhost:8080") as client:
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.flushdb()
        member_id = "user99_e2e_audit"
        payload = {
            "memberId": member_id,
            "lastTransactionUtcTs": "2026-02-01 10:00:00",
            "lastTransactionType": "BUY",
            "lastTransactionPointsBought": 150.0,
            "lastTransactionRevenueUsd": 75.0
        }

        response = await client.post("/process-transaction", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == ResponseStatus.SUCCESS
        assert "offer" in data

        # Verify Idempotency (Immediate side effect)
        is_duplicate = await r.exists(f"seen:{member_id}:{payload['lastTransactionUtcTs']}")
        assert is_duplicate == 1, "Idempotency key was not set in Redis"

        await asyncio.sleep(1.5)

        pending = await r.lrange(f"pending:{member_id}", 0, -1)
        assert len(pending) == 0, "Background task failed to remove transaction from PendingTracker"
        await r.flushdb()
        await r.close()


@pytest.mark.asyncio
async def test_multi_member_interleaved_transactions():
    """
    Scenario: Multiple unique members sending transactions simultaneously.
    Verifies:
    - Isolated idempotency keys for different member IDs.
    - Independent 'pending' lists are cleared correctly without cross-contamination.
    """
    async with httpx.AsyncClient(base_url="http://localhost:8080") as client:
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.flushdb()

        run_id = str(uuid.uuid4())[:8]
        mid_1 = f"alpha_{run_id}"
        mid_2 = f"beta_{run_id}"

        # Transaction for Member A
        resp1 = await client.post("/process-transaction", json={
            "memberId": mid_1,
            "lastTransactionUtcTs": "2026-02-04 12:00:00",
            "lastTransactionPointsBought": 100
        })
        assert resp1.status_code == 200

        # Transaction for Member B
        resp2 = await client.post("/process-transaction", json={
            "memberId": mid_2,
            "lastTransactionUtcTs": "2026-02-04 12:05:00",
            "lastTransactionPointsBought": 50
        })
        assert resp2.status_code == 200

        # Second transaction for Member A
        resp3 = await client.post("/process-transaction", json={
            "memberId": mid_1,
            "lastTransactionUtcTs": "2026-02-04 12:10:00",
            "lastTransactionPointsBought": 200
        })
        assert resp3.status_code == 200


        assert await r.exists(f"seen:{mid_1}:2026-02-04 12:00:00")
        assert await r.exists(f"seen:{mid_2}:2026-02-04 12:05:00")
        assert await r.exists(f"seen:{mid_1}:2026-02-04 12:10:00")

        await asyncio.sleep(1.5)

        pending_a = await r.lrange(f"pending:{mid_1}", 0, -1)
        pending_b = await r.lrange(f"pending:{mid_2}", 0, -1)

        assert len(pending_a) == 0, f"Member A pending list not cleared: {pending_a}"
        assert len(pending_b) == 0, f"Member B pending list not cleared: {pending_b}"

        await r.flushdb()
        await r.close()


@pytest.mark.asyncio
async def test_multi_member_history_persistence():
    """
    Scenario: Cross-service data validation.
    Verifies that transactions sent to the Processor (:8080) are actually
    persisted in the Member Service database (:8083) after background processing.
    """
    async with httpx.AsyncClient() as client:
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.flushdb()

        PROCESSOR_URL = "http://localhost:8080/process-transaction"
        MEMBER_SERVICE_URL = "http://localhost:8083/member_data"

        run_id = str(uuid.uuid4())[:8]
        mid_1 = f"alpha_{run_id}"
        mid_2 = f"beta_{run_id}"
        print(mid_1)
        print(mid_2)

        await client.post(PROCESSOR_URL, json={
            "memberId": mid_1, "lastTransactionUtcTs": "2026-02-04 12:00:00", "lastTransactionPointsBought": 100
        })

        await client.post(PROCESSOR_URL, json={
            "memberId": mid_2, "lastTransactionUtcTs": "2026-02-04 12:05:00", "lastTransactionPointsBought": 50
        })

        await client.post(PROCESSOR_URL, json={
            "memberId": mid_1, "lastTransactionUtcTs": "2026-02-04 12:10:00", "lastTransactionPointsBought": 200
        })

        await asyncio.sleep(2.0)

        resp_alpha = await client.get(f"{MEMBER_SERVICE_URL}/{mid_1}")
        assert resp_alpha.status_code == 200
        history_alpha = resp_alpha.json()

        assert len(history_alpha) == 2
        points = [tx["lastTransactionPointsBought"] for tx in history_alpha]
        assert 100 in points
        assert 200 in points

        resp_beta = await client.get(f"{MEMBER_SERVICE_URL}/{mid_2}")
        assert resp_beta.status_code == 200
        history_beta = resp_beta.json()

        assert len(history_beta) == 1
        assert history_beta[0]["lastTransactionPointsBought"] == 50

        await r.flushdb()
        await r.close()



@pytest.mark.asyncio
async def test_five_sequential_transactions_persistence():
    """
    Scenario: High-frequency sequential transactions for a single member.
    Verifies:
    - Persistence reliability over multiple events.
    - Data integrity: Matches sent points vs. received points in history.
    """
    async with httpx.AsyncClient() as client:
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.flushdb()

        unique_id = str(uuid.uuid4())[:8]
        mid = f"member_five_{unique_id}"
        print(mid)

        PROCESSOR_URL = "http://localhost:8080/process-transaction"
        MEMBER_SERVICE_URL = "http://localhost:8083/member_data"

        #Define 5 transactions with varying data
        transactions = [
            {"memberId": mid, "lastTransactionUtcTs": f"2026-02-04 13:0{i}:00", "lastTransactionPointsBought": 100 * i}
            for i in range(1, 6)
        ]

        for tx in transactions:
            resp = await client.post(PROCESSOR_URL, json=tx)
            await asyncio.sleep(3.0)
            assert resp.status_code == 200, f"Failed on transaction: {tx['lastTransactionUtcTs']}"

        await asyncio.sleep(2.5)

        response = await client.get(f"{MEMBER_SERVICE_URL}/{mid}")
        assert response.status_code == 200
        history = response.json()

        assert len(history) == 5, f"Expected 5 transactions, but found {len(history)}"

        sent_points = {tx["lastTransactionPointsBought"] for tx in transactions}
        received_points = {tx["lastTransactionPointsBought"] for tx in history}

        assert sent_points == received_points, "The points in history do not match the points sent."
        await r.flushdb()
        await r.close()


@pytest.mark.asyncio
async def test_end_to_end_logic_audit():
    """
    Scenario: Large-scale Business Logic Audit.
    Verifies:
    1. Feature Engine + Prediction correctly routes High-Value vs. Low-Value users.
    2. Offers match specific propensity scores (50% Discount vs 35% Bonus).
    3. 100% Data persistence across 10 distinct member records.
    """
    async with httpx.AsyncClient() as client:
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.flushdb()

        PROCESSOR_URL = "http://localhost:8080/process-transaction"
        MEMBER_SERVICE_URL = "http://localhost:8083/member_data"

        # Create 10 members with data designed to trigger specific logic
        # High points + High revenue triggers "50% Discount"
        # Low points + Low revenue triggers "35% Bonus"
        members_to_test = []
        for i in range(1, 11):
            unique_mid = f"audit_user_{i}_{uuid.uuid4().hex[:4]}"
            is_high_value = i > 7  # Last 3 users "High Value"

            members_to_test.append({
                "payload": {
                    "memberId": unique_mid,
                    "lastTransactionUtcTs": f"2026-02-04 15:{i:02d}:00",
                    "lastTransactionType": "buy",
                    "lastTransactionPointsBought": 5000.0 if is_high_value else 100.0,
                    "lastTransactionRevenueUsd": 250.0 if is_high_value else 5.0
                },
                "expected_offer": "50% Discount" if is_high_value else "35% Bonus"
            })

        for member in members_to_test:
            resp = await client.post(PROCESSOR_URL, json=member["payload"])

            assert resp.status_code == 200, f"API failed for {member['payload']['memberId']}"
            data = resp.json()

            # Assert Offer Logic: Verify the response matches our calculated expectation
            assert data["offer"] == member["expected_offer"], \
                f"Logic Error for {member['payload']['memberId']}: Expected {member['expected_offer']} but got {data['offer']}"

            # Assert Metadata
            assert data["memberId"] == member["payload"]["memberId"]
            assert data["status"] == "success"

        await asyncio.sleep(2.0)

        for member in members_to_test:
            mid = member["payload"]["memberId"]

            db_resp = await client.get(f"{MEMBER_SERVICE_URL}/{mid}")
            assert db_resp.status_code == 200

            history = db_resp.json()
            # Verify the specific member has exactly 1 record stored
            assert len(history) == 1, f"Data missing in :8083 for {mid}"

            stored = history[0]
            assert stored["lastTransactionUtcTs"] == member["payload"]["lastTransactionUtcTs"]
            assert float(stored["lastTransactionPointsBought"]) == member["payload"]["lastTransactionPointsBought"]

        await r.flushdb()
        await r.close()