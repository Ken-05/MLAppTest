from solution.app.observability.collector import ObservabilityCollector
from solution.app.schemas import ResponseStatus
from solution.app.config import settings

"""
Helper for checking and recording request uniqueness.
"""
async def check_idempotency(raw, obs: ObservabilityCollector, idempotency_service):
    """
    Returns ResponseStatus.DUPLICATE if seen,
    ResponseStatus.DEGRADED if Redis times out (consistency),
    or False if this is a new, valid transaction.
    """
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


