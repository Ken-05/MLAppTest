import httpx
from typing import Dict
from app.config import settings
from app.schemas import OfferRequest
from app.observability.metrics import metrics
from app.services.resilience import CircuitBreaker, ConcurrencyLimiter


class OfferClient:
    def __init__(self, client: httpx.AsyncClient, breaker: CircuitBreaker, limiter: ConcurrencyLimiter):
        self.client = client
        self.breaker = breaker
        self.limiter = limiter

    async def assign_offer(self, predictions: OfferRequest) -> str:
        if not self.breaker.allow_request():
            metrics.increment("offer_cb_open")
            return settings.DEFAULT_OFFER

        async def _call():
            resp = await self.client.post(f"{settings.OFFER_URL}/offer/assign", json=predictions.dict())
            resp.raise_for_status()
            return resp.json().get("offer", settings.DEFAULT_OFFER)

        try:
            offer = await self.limiter.run(_call)
            self.breaker.record_success()
            return offer
        except Exception:
            self.breaker.record_failure()
            metrics.increment("offer_errors")
            return settings.DEFAULT_OFFER
