import asyncio
import pytest
import numpy as np

from solution.app.services.feature_engine import FeatureEngine
from solution.app.schemas import TransactionIn, MemberFeatures, MemberData


"""
Unit tests for the FeatureEngine.
Focuses on mathematical accuracy, data cleaning, and chronological sorting.
"""

def test_feature_engine_basic():
    """Verifies that averages and ratios are calculated correctly for a standard history."""
    history = [
        TransactionIn(
            lastTransactionPointsBought=100,
            lastTransactionRevenueUsd=50,
            lastTransactionType="BUY",
            lastTransactionUtcTs="2024-01-01T10:20:12Z",
        ),
        TransactionIn(
            lastTransactionPointsBought=200,
            lastTransactionRevenueUsd=100,
            lastTransactionType="GIFT",
            lastTransactionUtcTs="2024-01-02T06:03:04Z",
        ),
    ]

    current = TransactionIn(
            lastTransactionPointsBought=300,
            lastTransactionRevenueUsd=150,
            lastTransactionType="REDEEM",
            lastTransactionUtcTs="2024-01-09T10:20:30Z",
    )

    features = FeatureEngine.compute_features(current, history)
    assert FeatureEngine._days_since(current, history) == 7

    assert features.AVG_POINTS_BOUGHT == 200
    assert features.AVG_REVENUE_USD == 100
    assert features.PCT_BUY_TRANSACTIONS == 1/3
    assert features.PCT_GIFT_TRANSACTIONS == 1/3
    assert features.PCT_REDEEM_TRANSACTIONS == 1/3


def test_feature_engine_comprehensive_edge_cases():
    """
    Ensures the engine handles 'dirty' inputs without crashing:
    1. Empty history lists.
    2. Dirty Data and NaNs
    2. Non-ISO garbage date strings.
    3. Missing (None) numerical fields.
    """
    # Test 1: Empty History
    current = TransactionIn(memberId="m1", lastTransactionPointsBought=100, lastTransactionUtcTs="2024-03-05T10:20:12Z")
    features = FeatureEngine.compute_features(current, [])
    assert features.AVG_POINTS_BOUGHT == 100.0
    assert features.LAST_3_TRANSACTIONS_AVG_POINTS_BOUGHT == 100.0

    # Test 2: Dirty Data / NaNs
    history = [MemberData(memberId="m1", lastTransactionPointsBought=None, lastTransactionUtcTs="garbage")]
    features = FeatureEngine.compute_features(current, history)
    assert features.AVG_POINTS_BOUGHT == 50.0 # (100 + 0) / 2
    assert features.LAST_3_TRANSACTIONS_AVG_POINTS_BOUGHT == 50.0

    # Test 3: Timezone string resilience
    assert FeatureEngine._days_since(current, history) == 0
    assert FeatureEngine._days_since(None, history) == 0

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

    history = [
        MemberData(memberId="m1", lastTransactionPointsBought=np.nan),
        MemberData(lastTransactionPointsBought=100.0, lastTransactionType="BUY"),
        None
    ]

    # Filter history because the engine shouldn't have to handle 'None' in the list
    clean_history = [h for h in history if h is not None]

    features = FeatureEngine.compute_features(current, clean_history)
    assert isinstance(features.AVG_POINTS_BOUGHT, float)
    assert not np.isnan(features.AVG_POINTS_BOUGHT)


def test_sort_transactions_chronological(feature_engine, unsorted_history):
    """Verify that an unsorted data gets sorted"""
    sorted_data = feature_engine.sort_transactions_by_time(unsorted_history, reverse=False)

    assert sorted_data[0].lastTransactionUtcTs == "2024-03-01T10:00:00Z"
    assert sorted_data[1].lastTransactionUtcTs == "2024-03-02T10:00:00Z"
    assert sorted_data[2].lastTransactionUtcTs == "2024-03-03T10:00:00Z"


def test_last_3_calculation_with_unsorted_input(feature_engine, unsorted_history):
    """
    Verifies that 'Last 3' features sort the data before slicing.
    Even if history is provided out of order, the window should pick the most recent events.
    """

    current = TransactionIn(
        memberId="m1",
        lastTransactionUtcTs="2024-03-04T10:00:00Z",
        lastTransactionPointsBought=40.0,
        lastTransactionRevenueUsd=20.0,
        lastTransactionType="BUY"
    )

    # Sequence should be: 10 (Mar 1), 20 (Mar 2), 30 (Mar 3), 40 (Mar 4)
    # Last 3: 20, 30, 40 -> Avg: 30.0
    features = feature_engine.compute_features(current, unsorted_history)

    assert features.LAST_3_TRANSACTIONS_AVG_POINTS_BOUGHT == 30.0
    assert features.AVG_POINTS_BOUGHT == 25.0


def test_days_since_with_unsorted_history(feature_engine, unsorted_history):
    """ Tests days since last transaction logic """
    current = TransactionIn(
        memberId="m1",
        lastTransactionUtcTs="2024-03-05T10:00:00Z",
        lastTransactionPointsBought=100.0,
        lastTransactionRevenueUsd=50.0,
        lastTransactionType="BUY"
    )
    sorted_history = feature_engine.sort_transactions_by_time(unsorted_history, reverse=False)
    days = feature_engine._days_since(current, sorted_history)
    assert days == 2


def test_edge_case_empty_history(feature_engine):
    """ Tests empty history with a transaction """
    current = TransactionIn(
        memberId="m1",
        lastTransactionUtcTs="2024-03-05T10:00:00Z",
        lastTransactionPointsBought=100.0,
        lastTransactionType="BUY"
    )

    features = feature_engine.compute_features(current, [])
    assert features.AVG_POINTS_BOUGHT == 100.0
    assert features.DAYS_SINCE_LAST_TRANSACTION == 0