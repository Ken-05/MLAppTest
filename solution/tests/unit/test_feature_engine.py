import asyncio
import pytest
# from unittest.mock import MagicMock

from solution.app.services.feature_engine import FeatureEngine
from solution.app.schemas import TransactionIn, MemberFeatures
from solution.app.services.resilience import CircuitBreaker, ConcurrencyLimiter, CircuitState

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


def test_single_transaction_user():
    # User with ZERO history
    current = {"lastTransactionUtcTs": "2024-01-01T12:00:00Z", "lastTransactionPointsBought": 50,
           "lastTransactionRevenueUsd": 20, "lastTransactionType": "BUY"}
    features = FeatureEngine.compute_feature(current, [])

    assert features["AVG_POINTS_BOUGHT"] == 50.0
    assert features["LAST_3_TRANSACTIONS_AVG_POINTS_BOUGHT"] == 50.0


def test_null_value_handling():
    # User with null/None fields
    current = {"lastTransactionUtcTs": None, "lastTransactionPointsBought": None,
           "lastTransactionRevenueUsd": None, "lastTransactionType": None}
    features = FeatureEngine.compute_feature(current, [])

    assert features["AVG_POINTS_BOUGHT"] == 0.0
    assert features["DAYS_SINCE_LAST_TRANSACTION"] == 0







# --------------------------
# CircuitBreaker Tests
# --------------------------

def test_circuit_allows_initial_requests():
    breaker = CircuitBreaker(failure_threshold=3, recovery_time=10)
    assert breaker.allow_request() is True
    assert breaker.state == CircuitState.CLOSED


def test_circuit_opens_after_threshold_failures():
    breaker = CircuitBreaker(failure_threshold=3, recovery_time=10)

    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state == CircuitState.CLOSED

    breaker.record_failure()
    assert breaker.state == CircuitState.OPEN
    assert breaker.allow_request() is False


def test_circuit_transitions_to_half_open_after_recovery(monkeypatch):
    breaker = CircuitBreaker(failure_threshold=1, recovery_time=5)

    breaker.record_failure()
    assert breaker.state == CircuitState.OPEN

    # Simulate time passing
    monkeypatch.setattr("time.time", lambda: breaker.last_failure_time + 6)

    assert breaker.allow_request() is True
    assert breaker.state == CircuitState.HALF_OPEN


def test_circuit_closes_on_success_after_half_open():
    breaker = CircuitBreaker(failure_threshold=1, recovery_time=5)

    breaker.record_failure()
    assert breaker.state == CircuitState.OPEN

    breaker.state = CircuitState.HALF_OPEN
    breaker.record_success()

    assert breaker.state == CircuitState.CLOSED
    assert breaker.failure_count == 0


def test_circuit_reopens_on_failure_after_half_open():
    breaker = CircuitBreaker(failure_threshold=1, recovery_time=5)

    breaker.state = CircuitState.HALF_OPEN
    breaker.record_failure()

    assert breaker.state == CircuitState.OPEN


# def test_circuit_logs_and_metrics_on_open(monkeypatch):
#     mock_logger = MagicMock()
#     breaker = CircuitBreaker(failure_threshold=1, recovery_time=5, logger=mock_logger, name="test")
#
#     breaker.record_failure()
#
#     mock_logger.error.assert_called_once()
#     assert breaker.state == CircuitState.OPEN


# --------------------------
# ConcurrencyLimiter Tests
# --------------------------

@pytest.mark.asyncio
async def test_concurrency_limiter_allows_task_execution():
    limiter = ConcurrencyLimiter(limit=1)

    async def sample_task():
        return "ok"

    result = await limiter.run(sample_task)
    assert result == "ok"


@pytest.mark.asyncio
async def test_concurrency_limiter_enforces_limit():
    limiter = ConcurrencyLimiter(limit=1)
    order = []

    async def task(name):
        order.append(f"start-{name}")
        await asyncio.sleep(0.05)
        order.append(f"end-{name}")
        return name

    # Start two tasks concurrently
    t1 = asyncio.create_task(limiter.run(task, "A"))
    await asyncio.sleep(0.01)  # Let A acquire the semaphore
    t2 = asyncio.create_task(limiter.run(task, "B"))

    await asyncio.gather(t1, t2)

    # Because limit=1, B must start after A finishes
    assert order == ["start-A", "end-A", "start-B", "end-B"]


@pytest.mark.asyncio
async def test_concurrency_limiter_propagates_exceptions():
    limiter = ConcurrencyLimiter(limit=1)

    async def failing_task():
        raise ValueError("boom")

    with pytest.raises(ValueError):
        await limiter.run(failing_task)


# @pytest.mark.asyncio
# async def test_concurrency_limiter_logs_on_failure():
#     mock_logger = MagicMock()
#     limiter = ConcurrencyLimiter(limit=1, logger=mock_logger, name="test")
#
#     async def failing_task():
#         raise RuntimeError("fail")
#
#     with pytest.raises(RuntimeError):
#         await limiter.run(failing_task)
#
#     mock_logger.error.assert_called_once()
