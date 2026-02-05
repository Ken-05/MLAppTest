import httpx
import json
from typing import List
from solution.app.schemas import MemberData, TransactionIn
from solution.app.config import settings
from solution.app.observability.metrics import metrics
from solution.app.services.resilience import CircuitBreaker, ConcurrencyLimiter

""" 
Client for interacting with the external Member Data service. 
Implements the Service Agent pattern with built-in resilience: 
    Circuit Breakers prevent cascading failures, and Concurrency 
    Limiters protect the downstream service from being overwhelmed.
"""
class MemberDataClient:
    def __init__(self, client: httpx.AsyncClient, breaker_get : CircuitBreaker, breaker_post: CircuitBreaker, limiter: ConcurrencyLimiter):
        self.client = client
        self.breaker_get = breaker_get
        self.breaker_post = breaker_post
        self.limiter = limiter
        # self.redis = redis


    async def get_member_data(self, member_id: str) -> List[MemberData]:
        # not using anymore cache_key = f"hist:{member_id}"
        # not cached = await self.redis.get(cache_key)
        # comment out if cached:
        #     metrics.increment("member_cache_hit")
        #     return json.loads(cached)

        if not await self.breaker_get.allow_request():
            metrics.increment("member_cb_open")
            raise RuntimeError("Member service circuit breaker for get is open")

        async def _call():
            resp = await self.client.get(f"{settings.MEMBER_DATA_URL}/member_data/{member_id}")
            if resp.status_code == 404:
                return []
            resp.raise_for_status()
            return [MemberData(**item) for item in resp.json()]

        try:
            data = await self.limiter.run(_call)
            # await self.redis.setex(cache_key, settings.MEMBER_CACHE_TTL_SECONDS, json.dumps(data))
            self.breaker_get.record_success()
            return data
        except Exception as e:
            self.breaker_get.record_failure()
            metrics.increment("member_fetch_errors")
            raise

    async def store_member_data(self, data: TransactionIn) -> None:
        if not await self.breaker_post.allow_request():
            metrics.increment("member_store_cb_open")
            raise RuntimeError("Member service circuit breaker for store is open")

        async def _call():
            await self.client.post(f"{settings.MEMBER_DATA_URL}/member_data", json=data.dict())

        try:
            await self.limiter.run(_call)
            # await self.redis.delete(f"hist:{data.memberId}")    # invalidate current cache for data update store

            self.breaker_post.record_success()
        except Exception as e:
            self.breaker_post.record_failure()
            metrics.increment("member_store_errors")
            raise
