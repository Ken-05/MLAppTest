import asyncio
import httpx
from typing import Dict
from solution.app.schemas import MemberFeatures, OfferRequest
from solution.app.config import settings
from solution.app.observability.metrics import metrics
from solution.app.services.resilience import CircuitBreaker, ConcurrencyLimiter


class PredictionClient:
    def __init__(self, client: httpx.AsyncClient, breaker: CircuitBreaker, limiter: ConcurrencyLimiter):
        self.client = client
        self.breaker = breaker
        self.limiter = limiter

    async def predict(self, features: MemberFeatures) -> OfferRequest:
        if not await self.breaker.allow_request():
            metrics.increment("prediction_cb_open")
            raise RuntimeError("Prediction circuit breaker open")

        async def _call():
            ats_task = self.client.post(f"{settings.PREDICTION_URL}/ml/ats/predict", json=features.dict())
            resp_task = self.client.post(f"{settings.PREDICTION_URL}/ml/resp/predict", json=features.dict())
            ats_resp, resp_resp = await asyncio.gather(ats_task, resp_task)
            ats_resp.raise_for_status()
            resp_resp.raise_for_status()
            return OfferRequest(
                ats_prediction=ats_resp.json()["prediction"],
                resp_prediction=resp_resp.json()["prediction"],
            )

        try:
            result = await self.limiter.run(_call)
            self.breaker.record_success()
            return result
        except Exception as e:
            self.breaker.record_failure()
            metrics.increment("prediction_errors")
            raise
