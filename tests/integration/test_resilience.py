import pytest
import asyncio
from solution.app.services.resilience import CircuitBreaker, ConcurrencyLimiter, CircuitState
from tests.conftest import resilience_components_3


# --------------------------
# CircuitBreaker Tests
# --------------------------
@pytest.mark.asyncio
async def test_circuit_allows_initial_requests(resilience_components_3):
    breaker = resilience_components_3["breaker"]
    assert await breaker.allow_request() is True
    assert breaker.state == CircuitState.CLOSED

@pytest.mark.asyncio
async def test_circuit_opens_after_threshold_failures(resilience_components_3):
    breaker = resilience_components_3["breaker"]

    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state == CircuitState.CLOSED

    breaker.record_failure()
    assert breaker.state == CircuitState.OPEN
    assert await breaker.allow_request() is False


@pytest.mark.asyncio
async def test_circuit_transitions_to_half_open_after_recovery():
    breaker = CircuitBreaker(failure_threshold=1, recovery_time=0.5)

    breaker.record_failure()
    assert breaker.state == CircuitState.OPEN

    await asyncio.sleep(0.6)  # Wait for recovery

    # Simulate 10 simultaneous requests hitting the half-open gate
    # Only the first one should initiate the 'trial'
    results = await asyncio.gather(*[breaker.allow_request() for _ in range(10)])
    assert breaker.state == CircuitState.HALF_OPEN
    assert results[0] is True  # Trial allowed for only one request
    assert results[1] is False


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


@pytest.mark.asyncio
async def test_circuit_breaker_half_open_exhaustion():
    """
    If the service is in HALF_OPEN, and the trial request is SLOW,
    do we block subsequent requests or let them flood?
    """

    cb = CircuitBreaker(failure_threshold=1, recovery_time=0.1)

    cb.record_failure()
    await asyncio.sleep(0.2)

    assert cb.state == CircuitState.OPEN
    # First request sets to HALF_OPEN
    allowed_1 = await cb.allow_request()
    assert cb.state == CircuitState.HALF_OPEN

    # Second request arriving 1ms later after first is tried
    allowed_2 = await cb.allow_request()

    # Only 1 request should be allowed in HALF_OPEN at a time
    assert allowed_1 is True
    assert allowed_2 is False



# --------------------------
# ConcurrencyLimiter Tests
# --------------------------

@pytest.mark.asyncio
async def test_concurrency_limiter_allows_task_execution(resilience_components):
    limiter = resilience_components["limiter"]

    async def sample_task():
        return "ok"

    result = await limiter.run(sample_task)
    assert result == "ok"


@pytest.mark.asyncio
async def test_concurrency_limiter_enforces_limit(resilience_components):
    limiter = resilience_components["limiter"]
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
async def test_concurrency_limiter_propagates_exceptions(resilience_components):
    limiter = resilience_components["limiter"]

    async def failing_task():
        raise ValueError("boom")

    # Exception should propagate
    with pytest.raises(ValueError):
        await limiter.run(failing_task)

    # Semaphore should be released after failure
    # If not released, this would hang
    async def succeeding_task():
        return "ok"

    result = await limiter.run(succeeding_task)
    assert result == "ok"
