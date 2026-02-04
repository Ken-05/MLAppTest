# solution/app/helpers/idempotency_helper.py
from solution.app.observability.collector import ObservabilityCollector
from solution.app.schemas import ResponseStatus
from solution.app.config import settings


async def check_idempotency(raw, obs: ObservabilityCollector, idempotency_service):
    """Returns True if duplicate, None if degraded, False otherwise"""
    result = await obs.check_idempotency(
        idempotency_service,
        raw.memberId,
        raw.lastTransactionUtcTs,
        settings.REDIS_TIMEOUT
    )
    if result is True:
        return ResponseStatus.DUPLICATE
    elif result is None:
        return ResponseStatus.DEGRADED
    return False


