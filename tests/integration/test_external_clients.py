import pytest
import httpx
import asyncio
from solution.app.services.member_client import MemberDataClient
from solution.app.services.prediction_client import PredictionClient
from solution.app.services.offer_client import OfferClient
from solution.app.schemas import MemberFeatures, OfferRequest, MemberData, TransactionIn
from unittest.mock import AsyncMock, MagicMock
from solution.app.helpers.history_helper import fetch_member_history
from solution.app.services.resilience import ConcurrencyLimiter, CircuitBreaker


"""
Integration tests for service clients.
Verifies connectivity and contract matching for Prediction, Offer, and Member services.
"""
@pytest.mark.asyncio
async def test_prediction_clients():
    """
    Tests the PredictionClient's ability to call external ML models
    and parse the response into an OfferRequest schema.
    """
    async with httpx.AsyncClient() as client:
        breaker = CircuitBreaker(failure_threshold=5, recovery_time=30)
        limiter = ConcurrencyLimiter(limit=10)
        pred_client = PredictionClient(client, breaker=breaker, limiter=limiter)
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
        preds = await pred_client.predict(features)
        preds_dict = preds.model_dump()
        assert "ats_prediction" in preds_dict
        assert "resp_prediction" in preds_dict


@pytest.mark.asyncio
async def test_offer_client():
    """Verifies that the OfferClient maps ML scores to a valid business offer string."""
    async with httpx.AsyncClient() as client:
        breaker = CircuitBreaker(failure_threshold=5, recovery_time=30)
        limiter = ConcurrencyLimiter(limit=10)
        offer_client = OfferClient(client, breaker=breaker, limiter=limiter)
        offer = await offer_client.assign_offer(OfferRequest(ats_prediction=100, resp_prediction=2))
        assert offer in ["50% Discount", "35% Bonus", "10% Bonus"]


@pytest.mark.asyncio
async def test_history_merge_consistency(tracker, breaker_get):
    """"
    Tests the aggregation logic: Combining data from the
    Persistent API + the Volatile Redis Pending Cache.
    """
    member_id="user_4300"

    # Mock observability for test
    obs = MagicMock()
    context_manager = MagicMock()
    context_manager.__aenter__ = AsyncMock()
    context_manager.__aexit__ = AsyncMock()
    obs.time_stage.return_value = context_manager

    # Mock Member Client
    client = AsyncMock()
    client.breaker_get = breaker_get
    client.get_member_data.return_value = [MemberData(memberId="user_4300", lastTransactionPointsBought=10)]

    payload = {"memberId": member_id, "lastTransactionPointsBought": 20}
    transaction_id = f"{member_id}:test"
    await tracker.add(member_id, transaction_id, payload)

    history = await fetch_member_history(TransactionIn(memberId=member_id), client, tracker, obs)

    assert len(history) == 2
    # Ensure values are merged correctly
    total_pts = sum(float(h.lastTransactionPointsBought if hasattr(h, 'lastTransactionPointsBought') else h[
        'lastTransactionPointsBought']) for h in history)
    assert total_pts == 30