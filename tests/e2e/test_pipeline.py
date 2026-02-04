import pytest
import httpx
import asyncio
import redis.asyncio as aioredis
from solution.app.config import settings
from solution.app.schemas import ResponseStatus


@pytest.mark.asyncio
async def test_e2e_with_redis_cleanup_no_ts():
    async with httpx.AsyncClient(base_url="http://localhost:8080") as client:
        r = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        await r.flushdb()
        mid = "user1_e2e_audit"

        resp = await client.post("/process-transaction", json={"memberId": mid, "lastTransactionPointsBought": 10})
        if resp.status_code != 200:
            print(f"ERROR BODY: {resp.text}")
        assert resp.status_code == 200
        # Debugging helper
        all_keys = await r.keys("*")
        print(f"DEBUG: All keys currently in Redis: {all_keys}")
        print(f"DEBUG: Looking for: seen:{mid}:None")

        # Verify Idempotency exists immediately
        assert await r.exists(f"seen:{mid}:None")  # Assuming no TS sent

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
