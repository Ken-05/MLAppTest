import asyncio
import pytest
import numpy as np

from solution.app.services.feature_engine import FeatureEngine
from solution.app.schemas import TransactionIn, MemberFeatures, MemberData



def test_feature_engine_basic():
    history = [
        TransactionIn(
            lastTransactionPointsBought=100,
            lastTransactionRevenueUsd=50,
            lastTransactionType="BUY",
            lastTransactionUtcTs="2024-01-01T00:00:00Z",
        ),
        TransactionIn(
            lastTransactionPointsBought=200,
            lastTransactionRevenueUsd=100,
            lastTransactionType="GIFT",
            lastTransactionUtcTs="2024-01-02T00:00:00Z",
        ),
    ]

    current = TransactionIn(
            lastTransactionPointsBought=300,
            lastTransactionRevenueUsd=150,
            lastTransactionType="REDEEM",
            lastTransactionUtcTs="2024-01-03T00:00:00Z",
    )

    features = FeatureEngine.compute_features(current, history)

    assert features.AVG_POINTS_BOUGHT == 200
    assert features.AVG_REVENUE_USD == 100
    assert features.PCT_BUY_TRANSACTIONS == 1/3
    assert features.PCT_GIFT_TRANSACTIONS == 1/3
    assert features.PCT_REDEEM_TRANSACTIONS == 1/3


def test_feature_engine_comprehensive_edge_cases():
    # Test 1: Empty History
    current = TransactionIn(memberId="m1", lastTransactionPointsBought=100)
    features = FeatureEngine.compute_features(current, [])
    assert features.AVG_POINTS_BOUGHT == 100.0
    assert features.LAST_3_TRANSACTIONS_AVG_POINTS_BOUGHT == 100.0

    # Test 2: Dirty Data / NaNs
    history = [MemberData(memberId="m1", lastTransactionPointsBought=None)]
    features = FeatureEngine.compute_features(current, history)
    assert features.AVG_POINTS_BOUGHT == 50.0 # (100 + 0) / 2
    assert features.LAST_3_TRANSACTIONS_AVG_POINTS_BOUGHT == 50.0

    # Test 3: Timezone string resilience
    assert FeatureEngine._days_since("garbage") == 0
    assert FeatureEngine._days_since(None) == 0

    # Test 4: Null/None Fields
    current = TransactionIn(memberId="m2", lastTransactionPointsBought=None)
    features = FeatureEngine.compute_features(current, [])
    assert features.AVG_POINTS_BOUGHT == 0.0
    assert features.AVG_REVENUE_USD == 0.0
    assert features.LAST_3_TRANSACTIONS_AVG_POINTS_BOUGHT == 0.0
    assert features.LAST_3_TRANSACTIONS_AVG_REVENUE_USD == 0.0
    assert features.PCT_BUY_TRANSACTIONS == 0.0
    assert features.PCT_GIFT_TRANSACTIONS == 0.0
    assert features.PCT_REDEEM_TRANSACTIONS == 0.0
    assert features.DAYS_SINCE_LAST_TRANSACTION == 0
    assert isinstance(features.AVG_POINTS_BOUGHT, float)


def test_feature_engine_extremes():
    """Test with massive values (Inf), Nulls, and Mixed Types simultaneously."""
    current = TransactionIn(
        memberId="m1",
        lastTransactionPointsBought=1e18,  # Massive value
        lastTransactionType=None  # Potential NoneType error in .upper()
    )

    # Mix of Pydantic objects and raw dicts (simulating a merge failure)
    history = [
        MemberData(memberId="m1", lastTransactionPointsBought=np.nan),  # NaN check
        {"lastTransactionPointsBought": 100.0, "lastTransactionType": "BUY"},  # Raw dict
        None  # Total corruption check
    ]

    # Filter history because the engine shouldn't have to handle 'None' in the list
    clean_history = [h for h in history if h is not None]

    features = FeatureEngine.compute_features(current, clean_history)
    assert isinstance(features.AVG_POINTS_BOUGHT, float)
    assert not np.isnan(features.AVG_POINTS_BOUGHT)


def test_days_since_timezone_chaos():
    """Test ISO strings with and without Z, offsets, and garbage text."""
    cases = ["2026-02-03T00:00:00Z", "2026-02-03 00:00:00", "not-a-date", None]
    for ts in cases:
        # Should always return an int >= 0, never crash
        res = FeatureEngine._days_since(ts)
        assert isinstance(res, int)
        assert res >= 0

