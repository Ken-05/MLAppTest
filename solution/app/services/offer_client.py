import httpx
from typing import Dict
from solution.app.config import settings
from solution.app.schemas import OfferRequest
from solution.app.observability.metrics import metrics
from solution.app.services.resilience import CircuitBreaker, ConcurrencyLimiter

"""
Client for the final offer assignment service.
Translates ML predictions into a specific member offer.
"""
class OfferClient:
    def __init__(self, client: httpx.AsyncClient, breaker: CircuitBreaker, limiter: ConcurrencyLimiter):
        self.client = client
        self.breaker = breaker
        self.limiter = limiter

    async def assign_offer(self, predictions: OfferRequest) -> str:
        if not await self.breaker.allow_request():
            metrics.increment("offer_cb_open")
            raise RuntimeError("Offer circuit breaker open")

        async def _call():
            resp = await self.client.post(f"{settings.OFFER_URL}/offer/assign", json=predictions.dict())
            resp.raise_for_status()
            return resp.json()["offer"]

        try:
            offer = await self.limiter.run(_call)
            self.breaker.record_success()
            return offer
        except Exception as e:
            self.breaker.record_failure()
            metrics.increment("offer_errors")
            raise
