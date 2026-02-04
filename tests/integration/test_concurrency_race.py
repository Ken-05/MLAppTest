import pytest
import asyncio
from solution.app.helpers import history_helper
from unittest.mock import AsyncMock
from solution.app.schemas import TransactionIn


@pytest.mark.asyncio
async def test_high_frequency_consistency_race():
    """
    Simulate Request A and Request B for the same user.
    Request A is still 'pending' in Redis while Request B starts.
    """
    member_id = "race_user_1"
    tracker = AsyncMock()
    # Simulate Request A already added this to Redis
    tracker.get_all.return_value = [{"payload": {"memberId": member_id, "lastTransactionPointsBought": 500}}]

    client = AsyncMock()
    client.get_member_data.return_value = []  # DB hasn't updated yet!

    obs = AsyncMock()

    # Act: Request B fetches history
    history = await history_helper.fetch_member_history(
        TransactionIn(memberId=member_id), client, tracker, obs
    )

    # Assert: Request B MUST see Request A's data from the tracker
    assert len(history) == 1
    assert history[0].lastTransactionPointsBought == 500