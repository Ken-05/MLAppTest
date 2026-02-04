# tests/conftest.py
import pytest
import pytest_asyncio
import httpx
import redis.asyncio as redis
from solution.app.services.pending_tracker import PendingTracker
from solution.app.services.resilience import CircuitBreaker, ConcurrencyLimiter


@pytest_asyncio.fixture
async def tracker():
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
    client = redis.from_url("redis://localhost:6379/1")
    await client.flushdb()
    await client.close()