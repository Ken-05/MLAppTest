import asyncio
import httpx
from typing import Dict
from app.schemas import MemberFeatures, OfferRequest
from app.config import settings
from app.observability.metrics import metrics
from app.services.resilience import CircuitBreaker, ConcurrencyLimiter


class PredictionClient:
    def __init__(self, client: httpx.AsyncClient, breaker: CircuitBreaker, limiter: ConcurrencyLimiter):
        self.client = client
        self.breaker = breaker
        self.limiter = limiter

    async def predict(self, features: MemberFeatures) -> Dict[str, float]:
        if not self.breaker.allow_request():
            metrics.increment("prediction_cb_open")
            return {}

        async def _call():
            ats_task = self.client.post(f"{settings.PREDICTION_URL}/ml/ats/predict", json=features)
            resp_task = self.client.post(f"{settings.PREDICTION_URL}/ml/resp/predict", json=features)
            ats_resp, resp_resp = await asyncio.gather(ats_task, resp_task)
            ats_resp.raise_for_status()
            resp_resp.raise_for_status()
            return OfferRequest(
                ats_prediction=ats_resp.json().get("prediction"),
                resp_prediction=resp_resp.json().get("prediction"),
            )

        try:
            result = await self.limiter.run(_call)
            self.breaker.record_success()
            return result
        except Exception:
            self.breaker.record_failure()
            metrics.increment("prediction_errors")
            return {}
