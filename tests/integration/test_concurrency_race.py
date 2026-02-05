import pytest
import asyncio
from solution.app.helpers import history_helper
from unittest.mock import AsyncMock, MagicMock
from solution.app.schemas import TransactionIn


"""
Integration test for 'Read-After-Write' consistency.
Verifies that the system can see data that has been submitted but not yet 
permanently persisted in the downstream Member Service database.
"""
@pytest.mark.asyncio
async def test_high_frequency_consistency_race(tracker, breaker_get):
    """
    SCENARIO:
    A user submits a transaction (Request A). While Request A is being processed
    but not yet stored in the Member Service, Request B arrives for the same user.

    EXPECTED BEHAVIOR:
    Request B must fetch the history from the 'Pending Tracker' (Redis) to ensure
    it has the most up-to-date view of the user's state.
    """

    member_id = "race_user_1"

    payload = {"memberId": member_id, "lastTransactionPointsBought": 500}
    transaction_id = f"{member_id}:test"
    await tracker.add(member_id, transaction_id, payload)

    # Mock the 'client' to simulate the Database being slow/empty
    client = AsyncMock()
    client.breaker_get = breaker_get
    client.get_member_data.return_value = []

    # Mock observability for test
    obs = MagicMock()
    context_manager = MagicMock()
    context_manager.__aenter__ = AsyncMock()
    context_manager.__aexit__ = AsyncMock()
    obs.time_stage.return_value = context_manager

    history = await history_helper.fetch_member_history(
        TransactionIn(memberId=member_id), client, tracker, obs
    )

    # Assert: Request B MUST see Request A's data from the tracker
    assert len(history) == 1
    assert history[0].lastTransactionPointsBought == 500

