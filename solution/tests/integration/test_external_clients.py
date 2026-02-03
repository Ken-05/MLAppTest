import pytest
import httpx
from solution.app.services.member_client import MemberDataClient
from solution.app.services.prediction_client import PredictionClient
from solution.app.services.offer_client import OfferClient
from solution.app.schemas import MemberFeatures, OfferRequest, MemberData

import asyncio
from unittest.mock import AsyncMock, MagicMock
from solution.app.helpers.history_helper import fetch_member_history

@pytest.mark.asyncio
async def test_prediction_clients():
    async with httpx.AsyncClient() as client:
        pred_client = PredictionClient(client, breaker=None, limiter=None)
        features = MemberFeatures(
            AVG_POINTS_BOUGHT=100,
            AVG_REVENUE_USD=50,
            LAST_3_TRANSACTIONS_AVG_POINTS_BOUGHT=100,
            LAST_3_TRANSACTIONS_AVG_REVENUE_USD=50,
            PCT_BUY_TRANSACTIONS=0.5,
            PCT_GIFT_TRANSACTIONS=0.3,
            PCT_REDEEM_TRANSACTIONS=0.2,
            DAYS_SINCE_LAST_TRANSACTION=5,
        )
        preds = await pred_client.predict(features.dict())
        assert "ats_prediction" in preds
        assert "resp_prediction" in preds


@pytest.mark.asyncio
async def test_offer_client():
    async with httpx.AsyncClient() as client:
        offer_client = OfferClient(client, breaker=None, limiter=None)
        offer = await offer_client.assign_offer(OfferRequest(ats_prediction=100, resp_prediction=2))
        assert offer in ["50% Discount", "35% Bonus"]


@pytest.mark.asyncio
async def test_history_merge_consistency():
    """Tests Merging API data with Redis Pending data"""
    raw = MagicMock(memberId="user_4300")
    obs = MagicMock()

    # Mock Member Client (Source of Truth)
    client = AsyncMock()
    client.get_member_data.return_value = [MemberData(memberId="user_4300", lastTransactionPointsBought=10)]

    # Mock Pending Tracker (Transactions in flight)
    tracker = AsyncMock()
    tracker.get_all.return_value = [{"payload": {"memberId": "user_4300", "lastTransactionPointsBought": 20}}]

    history = await fetch_member_history(raw, client, tracker, obs)

    assert len(history) == 2
    # Ensure values are merged correctly
    total_pts = sum(float(h.lastTransactionPointsBought if hasattr(h, 'lastTransactionPointsBought') else h[
        'lastTransactionPointsBought']) for h in history)
    assert total_pts == 30