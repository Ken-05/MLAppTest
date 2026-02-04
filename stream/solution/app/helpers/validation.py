# solution/app/helpers/validation.py
from fastapi import HTTPException, status
from solution.app.schemas import TransactionIn
from solution.app.observability.collector import ObservabilityCollector


def validate_transaction(raw: TransactionIn, obs: ObservabilityCollector):
    # validate memberID
    if not raw.memberId:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="memberId is required"
        )
    # Partial data warning
    obs.warn_partial_transaction(raw)
