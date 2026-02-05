import pytest
import asyncio
from fastapi import HTTPException
from solution.app.helpers import validation
from solution.app.helpers import idempotency_helper
from solution.app.services.idempotency import IdempotencyService
from unittest.mock import AsyncMock

"""
Tests for input validation and request uniqueness.
"""
def test_validation_rejects_missing_member():
    """Ensures the API fails fast (422) if the critical 'memberId' is missing."""
    class MockObs:
        def warn_partial_transaction(self, x): pass

    class MockTxn:
        memberId = None

        def dict(self): return {}

    with pytest.raises(HTTPException) as exc:
        validation.validate_transaction(MockTxn(), MockObs())
    assert exc.value.status_code == 422


@pytest.mark.asyncio
async def test_idempotency_logic_blocks_exact_matches():
    """
    Verifies the Double-Submit protection.
    The first request should be recorded, and the second identical request must be blocked.
    """
    # Use a fake in-memory dict to simulate Redis
    seen = set()

    class MockRedis:
        async def exists(self, key):
            return "1" if key in seen else None

        async def setex(self, key, ttl, value):
            seen.add(key)

    redis = MockRedis()
    service = IdempotencyService(redis, ttl_seconds=60)

    # First mark_seen should succeed
    is_duplicate_1 = await service.is_duplicate("member_1", "ts1")
    assert is_duplicate_1 is False
    await service.mark_seen("member_1", "ts1")

    # Second call should detect duplicate
    is_duplicate_2 = await service.is_duplicate("member_1", "ts1")
    assert is_duplicate_2 is True
