from fastapi import HTTPException, status
from solution.app.schemas import TransactionIn
from solution.app.observability.collector import ObservabilityCollector

"""
Input validation and data quality checks.
Uses FastAPI HTTPException for hard failures and Observability warnings 
for non-critical missing fields.
Required: a memberID for transaction
"""
def validate_transaction(raw: TransactionIn, obs: ObservabilityCollector):
    # validate memberID
    if not raw.memberId:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="memberId is required"
        )
    # Partial data warning
    obs.warn_partial_transaction(raw)
