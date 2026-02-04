from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class TransactionIn(BaseModel):
    memberId: Optional[str] = None
    lastTransactionUtcTs: Optional[str] = "UNRECORDED"
    lastTransactionType: Optional[str] = "UNKNOWN"
    lastTransactionPointsBought: Optional[float] = 0.0
    lastTransactionRevenueUsd: Optional[float] = 0.0

class MemberData(TransactionIn):
    pass

class MemberFeatures(BaseModel):
    AVG_POINTS_BOUGHT: float
    AVG_REVENUE_USD: float
    LAST_3_TRANSACTIONS_AVG_POINTS_BOUGHT: float
    LAST_3_TRANSACTIONS_AVG_REVENUE_USD: float
    PCT_BUY_TRANSACTIONS: float
    PCT_GIFT_TRANSACTIONS: float
    PCT_REDEEM_TRANSACTIONS: float
    DAYS_SINCE_LAST_TRANSACTION: int

class PredictionResponse(BaseModel):
    prediction: float

class OfferRequest(BaseModel):
    ats_prediction: float
    resp_prediction: float

class OfferResponse(BaseModel):
    offer: str

class ResponseStatus(str, Enum):
    DEGRADED = "degraded"
    SUCCESS = "success"
    DUPLICATE = "duplicate"

class OfferResult(BaseModel):
    memberId: str
    offer: str
    status: ResponseStatus

class FetchStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"

class FeatureStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"

class PredictStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"

class OfferStatus(str, Enum):
    SUCCESS = "success"
    FAILED = "failed"


