import pytest
import asyncio
from solution.app.helpers import history_helper
from unittest.mock import AsyncMock, MagicMock
from solution.app.schemas import TransactionIn


# tests/integration/test_concurrency_race.py

@pytest.mark.asyncio
async def test_high_frequency_consistency_race(tracker, breaker_get):
    """
    Simulate Request A and Request B for the same user.
    Request A is still 'pending' in Redis while Request B starts.
    """
    member_id = "race_user_1"

    payload = {"memberId": member_id, "lastTransactionPointsBought": 500}
    transaction_id = f"{member_id}:test"
    await tracker.add(member_id, transaction_id, payload)

    # Mock the 'client' (API) to simulate the Database being slow/empty
    client = AsyncMock()
    client.breaker_get = breaker_get
    client.get_member_data.return_value = []

    # Mock observability for test
    obs = MagicMock()
    context_manager = MagicMock()
    context_manager.__aenter__ = AsyncMock()
    context_manager.__aexit__ = AsyncMock()
    obs.time_stage.return_value = context_manager

    # Request B fetches history
    history = await history_helper.fetch_member_history(
        TransactionIn(memberId=member_id), client, tracker, obs
    )

    # Assert: Request B MUST see Request A's data from the tracker
    assert len(history) == 1
    assert history[0].lastTransactionPointsBought == 500