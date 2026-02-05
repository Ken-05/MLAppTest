import pytest
import pytest_asyncio
import httpx
import redis.asyncio as redis

from solution.app.schemas import MemberData
from solution.app.services.feature_engine import FeatureEngine
from solution.app.services.pending_tracker import PendingTracker
from solution.app.services.resilience import CircuitBreaker, ConcurrencyLimiter


"""
Global test configuration and shared fixtures.
Handles some lifecycle management for external dependencies like Redis and HTTP clients.
"""
@pytest.fixture
def feature_engine():
    return FeatureEngine()

@pytest.fixture
def unsorted_history():
    """Provides a list of transactions out of chronological order to test sorting logic."""
    return [
        MemberData(memberId="m1", lastTransactionUtcTs="2024-03-02T10:00:00Z",
                   lastTransactionPointsBought=20.0, lastTransactionRevenueUsd=10.0, lastTransactionType="BUY"),
        MemberData(memberId="m1", lastTransactionUtcTs="2024-03-03T10:00:00Z",
                   lastTransactionPointsBought=30.0, lastTransactionRevenueUsd=15.0, lastTransactionType="BUY"),
        MemberData(memberId="m1", lastTransactionUtcTs="2024-03-01T10:00:00Z",
                   lastTransactionPointsBought=10.0, lastTransactionRevenueUsd=5.0, lastTransactionType="BUY"),
    ]

@pytest_asyncio.fixture
async def tracker():
    """Provides a PendingTracker instance connected to a dedicated test Redis database."""
    client = redis.from_url("redis://localhost:6379/1", decode_responses=True)
    yield PendingTracker(client, ttl_seconds = 600)
    await client.close()


@pytest_asyncio.fixture
async def breaker_get():
    yield CircuitBreaker(failure_threshold=5,recovery_time=30)

# async def obs():

@pytest_asyncio.fixture
async def http_client():
    async with httpx.AsyncClient() as client:
        yield client

@pytest.fixture
def resilience_components_3():
    return {
        "breaker": CircuitBreaker(failure_threshold=3, recovery_time=10),
        "limiter": ConcurrencyLimiter(limit=5)
    }

@pytest.fixture
def resilience_components():
    return {
        "breaker": CircuitBreaker(failure_threshold=10, recovery_time=60),
        "limiter": ConcurrencyLimiter(limit=1)
    }


@pytest_asyncio.fixture(autouse=True)
async def clean_redis():
    """Ensures a fresh state by wiping the test Redis database before every test."""
    client = redis.from_url("redis://localhost:6379/1")
    await client.flushdb()
    await client.close()