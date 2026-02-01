import pytest
import httpx
import time
from solution.app.schemas import TransactionIn

@pytest.mark.asyncio
async def test_end_to_end_pipeline():
    payload = TransactionIn(
        memberId="test_member",
        lastTransactionUtcTs="2024-01-01T00:00:00Z",
        lastTransactionType="BUY",
        lastTransactionPointsBought=100,
        lastTransactionRevenueUsd=50,
    )



    async with httpx.AsyncClient() as client:
        start_time = time.time()
        resp = await client.post("http://localhost:5000/process-transaction", json=payload)
        latency = (time.time() - start_time) * 1000

        assert resp.status_code == 200
        data = resp.json()
        assert "offer" in data
        assert data["memberId"] == "test_member"
        print(f"E2E Latency: {latency:.2f}ms")