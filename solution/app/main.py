import time
import asyncio
from fastapi import FastAPI, Request, Response, BackgroundTasks, HTTPException, status
from fastapi.responses import JSONResponse
import httpx
import redis.asyncio as redis
from contextlib import asynccontextmanager
import logging
import json
from datetime import datetime

from solution.app.observability.collector import ObservabilityCollector
from solution.app.schemas import TransactionIn, OfferResult, MemberFeatures, OfferRequest, ResponseStatus, FetchStatus, FeatureStatus, PredictStatus, OfferStatus
from solution.app.config import settings
from solution.app.services.member_client import MemberDataClient
from solution.app.services.pending_tracker import PendingTracker
from solution.app.services.prediction_client import PredictionClient
from solution.app.services.offer_client import OfferClient
from solution.app.services.feature_engine import FeatureEngine
from solution.app.services.idempotency import IdempotencyService
from solution.app.services.resilience import CircuitBreaker, ConcurrencyLimiter
from solution.app.observability.log_utils import setup_logging, generate_request_id, RequestLogger
from solution.app.observability.metrics import metrics
from solution.app.helpers import (
    validation, idempotency_helper, history_helper,
    features_helper, prediction_helper, offer_helper,
    persistence_helper
)



setup_logging(settings.LOG_LEVEL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(timeout=httpx.Timeout(settings.HTTP_TIMEOUT), limits=httpx.Limits(max_connections=settings.MAX_CONNECTIONS))
    app.state.redis = redis.from_url(settings.REDIS_URL, decode_responses=True, socket_timeout=settings.REDIS_TIMEOUT, socket_connect_timeout=settings.REDIS_TIMEOUT)
    # Resilience components
    app.state.cb_member_get = CircuitBreaker(settings.CB_FAILURE_THRESHOLD, settings.CB_RECOVERY_SECONDS)
    app.state.cb_member_post = CircuitBreaker(settings.CB_FAILURE_THRESHOLD, settings.CB_RECOVERY_SECONDS)
    app.state.cb_prediction = CircuitBreaker(settings.CB_FAILURE_THRESHOLD, settings.CB_RECOVERY_SECONDS)
    app.state.cb_offer = CircuitBreaker(settings.CB_FAILURE_THRESHOLD, settings.CB_RECOVERY_SECONDS)
    app.state.limiter = ConcurrencyLimiter(settings.EXTERNAL_CONCURRENCY_LIMIT)
    app.state.idempotency = IdempotencyService(app.state.redis, settings.IDEMPOTENCY_TTL_SECONDS)
    app.state.pending_tracker = PendingTracker(app.state.redis,ttl_seconds=settings.PENDING_TTL_SECONDS)

    # Global flush registry for per-request collectors
    app.state.flush_registry = set()

    # Performance Optimization: Offloads blocking CPU tasks (Feature Engineering)
    # to 40 background threads, keeping the main Event Loop free for I/O.
    #loop = asyncio.get_running_loop()
    #loop.set_default_executor(ThreadPoolExecutor(max_workers=32))

    yield
    # Ensure all background observability tasks (logs/metrics) are completed
    # before the worker shuts down to prevent data loss.
    if app.state.flush_registry:
        await asyncio.gather(*app.state.flush_registry, return_exceptions=True)
    await app.state.http.aclose()
    await app.state.redis.close()


app = FastAPI(lifespan=lifespan)


@app.get("/health")
async def health():
    try:
        await app.state.redis.ping()
        return {"status": "ok"}
    except Exception:
        return Response(status_code=503)


@app.get("/metrics")
async def get_metrics():
    # Exposes the snapshot from Metrics class
    return metrics.snapshot()


@app.post("/process-transaction", response_model=OfferResult)
async def process_transaction(raw: TransactionIn, request: Request, background_tasks: BackgroundTasks):
    """
        Orchestrates the transaction flow:
        Validates -> Checks Idempotency -> Fetches History -> Predicts -> Assigns Offer.
        Returns a default offer (Degraded status) if non-critical external services fail.
        """
    app_logger = logging.getLogger("App")
    logger = RequestLogger(app_logger, generate_request_id())
    obs = ObservabilityCollector(metrics, logger, app.state.redis, app.state.flush_registry)

    validation.validate_transaction(raw, obs)

    # Idempotency check
    idempotency_status = await idempotency_helper.check_idempotency(raw, obs, app.state.idempotency)
    if idempotency_status in (ResponseStatus.DUPLICATE, ResponseStatus.DEGRADED):
        return OfferResult(memberId=raw.memberId,
                           offer="duplicate" if idempotency_status == ResponseStatus.DUPLICATE else settings.DEFAULT_OFFER,
                           status=idempotency_status)

    # Clients
    member_client = MemberDataClient(app.state.http, breaker_get=app.state.cb_member_get,
                                     breaker_post=app.state.cb_member_post, limiter=app.state.limiter)
    prediction_client = PredictionClient(app.state.http, app.state.cb_prediction, app.state.limiter)
    offer_client = OfferClient(app.state.http, app.state.cb_offer, app.state.limiter)



    # Fetch history
    history = await history_helper.fetch_member_history(raw, member_client, app.state.pending_tracker, obs)
    if history is None:
        return OfferResult(memberId=raw.memberId, offer=settings.DEFAULT_OFFER, status=ResponseStatus.DEGRADED)

    # Feature engineering
    features = await features_helper.compute_features(raw, history, obs)
    if features is None:
        return OfferResult(memberId=raw.memberId, offer=settings.DEFAULT_OFFER, status=ResponseStatus.DEGRADED)

    # Add transaction to pending tracker in cache
    await persistence_helper.cache_member_data_pending(raw, app.state.pending_tracker, obs)

    # Predictions
    predictions = await prediction_helper.predict_for_member(raw, features, prediction_client, obs)
    if predictions is None:
        return OfferResult(memberId=raw.memberId, offer=settings.DEFAULT_OFFER, status=ResponseStatus.DEGRADED)

    # Offer assignment
    offer = await offer_helper.assign_offer(raw, features, predictions, offer_client, obs)

    # Fire-and-forget: Persist data to the main DB after responding to the user
    # to keep latency low.
    background_tasks.add_task(persistence_helper.store_member_data_with_tracking, raw, member_client,
                              app.state.pending_tracker, obs)

    # Flush observability asynchronously
    background_tasks.add_task(obs.flush)

    return OfferResult(memberId=raw.memberId, offer=offer, status=ResponseStatus.SUCCESS)



