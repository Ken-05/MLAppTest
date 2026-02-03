import time
import asyncio
from fastapi import FastAPI, Request, Response, BackgroundTasks, HTTPException, status
from fastapi.responses import JSONResponse
import httpx
import redis.asyncio as redis
from contextlib import asynccontextmanager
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
from solution.app.observability.logging import setup_logging, generate_request_id, RequestLogger
from solution.app.observability.metrics import metrics



setup_logging(settings.LOG_LEVEL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(timeout=httpx.Timeout(settings.HTTP_TIMEOUT), limits=httpx.Limits(max_connections=settings.MAX_CONNECTIONS))
    app.state.redis = redis.from_url(settings.REDIS_URL, decode_responses=True, socket_timeout=settings.REDIS_TIMEOUT, socket_connect_timeout=settings.REDIS_TIMEOUT)

    # Resilience components
    app.state.cb_member_get = CircuitBreaker(settings.CB_FAILURE_THRESHOLD, settings.CB_RECOVERY_SECONDS)
    app.state.cb_member_post = CircuitBreaker(settings.CB_FAILURE_THRESHOLD, settings.CB_RECOVERY_SECONDS)
    # app.state.cb_member = CircuitBreaker(settings.CB_FAILURE_THRESHOLD, settings.CB_RECOVERY_SECONDS)
    app.state.cb_prediction = CircuitBreaker(settings.CB_FAILURE_THRESHOLD, settings.CB_RECOVERY_SECONDS)
    app.state.cb_offer = CircuitBreaker(settings.CB_FAILURE_THRESHOLD, settings.CB_RECOVERY_SECONDS)
    app.state.limiter = ConcurrencyLimiter(settings.EXTERNAL_CONCURRENCY_LIMIT)
    app.state.idempotency = IdempotencyService(app.state.redis, settings.IDEMPOTENCY_TTL_SECONDS)

    app.state.pending_tracker = PendingTracker(app.state.redis,ttl_seconds=settings.PENDING_TTL_SECONDS)

    yield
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


@app.post("/process-transaction", response_model=OfferResult)
async def process_transaction(raw: TransactionIn, request: Request, background_tasks: BackgroundTasks):
    request_id = generate_request_id()
    logger = RequestLogger(app.logger if hasattr(app, "logger") else app, request_id)
    obs = ObservabilityCollector(metrics, logger, app.state.redis)


    async def store_member_data_with_tracking():
        try:
            await member_client.store_member_data(raw)
            await app.state.pending_tracker.remove(raw.memberId, transaction_id)
        except Exception as e:
            obs.increment("store_member_data_failed")
            obs.log_error("store_member_data_failed", memberId=raw.memberId, error=str(e))
            obs.push_dlq("dlq:store_member_data_failed", obs.build_dlq_payload("store_member_data", raw, None, str(e)))




    # Validation
    # validate memberID
    if not raw.memberId:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="memberId is required")

    # Partial data warning
    obs.warn_partial_transaction(raw)

    # Idempotency check
    idempotent = await obs.check_idempotency(app.state.idempotency, raw.memberId, raw.lastTransactionUtcTs,
                                             settings.REDIS_TIMEOUT)
    if idempotent is True:
        return OfferResult(memberId=raw.memberId, offer="duplicate", status=ResponseStatus.DUPLICATE)
    elif idempotent is None:
        return OfferResult(memberId=raw.memberId, offer=settings.DEFAULT_OFFER, status=ResponseStatus.DEGRADED)


    # Clients
    member_client = MemberDataClient(app.state.http, breaker_get=app.state.cb_member_get,
                                     breaker_post=app.state.cb_member_post, limiter=app.state.limiter)
    prediction_client = PredictionClient(app.state.http, app.state.cb_prediction, app.state.limiter)
    offer_client = OfferClient(app.state.http, app.state.cb_offer, app.state.limiter)


    # Add transaction to pending tracker in cache
    transaction_id = f"{raw.memberId}:{raw.lastTransactionUtcTs}"
    try:
        await app.state.pending_tracker.add(raw.memberId, transaction_id, raw.dict())
    except Exception as e:
        obs.increment("pending_tracker_add_failed")
        obs.log_error("pending_tracker_add_failed", memberId=raw.memberId, error=str(e))
        obs.push_dlq("dlq:pending_tracker_failed", obs.build_dlq_payload("pending_tracker", raw, None, str(e)))


    # Fetch history
    async with obs.time_stage("fetch_history"):
        try:
            history = await member_client.get_member_data(raw.memberId)
            pending = await app.state.pending_tracker.get_all(raw.memberId)
            # Merge pending transactions into history
            if pending:
                history += [p["payload"] for p in pending]
                # history.sort(key=lambda x: x["lastTransactionUtcTs"])
        except Exception as e:
            history = []
            obs.increment("member_fetch_errors")
            obs.log_error("member_history_fetch_failed", memberId=raw.memberId, error=str(e))
            obs.push_dlq("dlq:member_history_failed", obs.build_dlq_payload("member_history", raw, None, str(e)))
            return OfferResult(memberId=raw.memberId, offer=settings.DEFAULT_OFFER, status=ResponseStatus.DEGRADED)

    # Feature engineering
    async with obs.time_stage("feature_engineering"):
        try:
            # prevent event loop starvation because of synchronous numpy operations
            features = await asyncio.to_thread(FeatureEngine.compute_features, raw, history) # offload to worker thread in thread pool
            obs.log_info("features_computed", memberId=raw.memberId, features=features.dict())
        except Exception as e:
            features = None
            obs.increment("feature_engineering_errors")
            obs.log_error("feature_engineering_failed", memberId=raw.memberId, error=str(e))
            obs.push_dlq("dlq:feature_engineering_failed",
                         obs.build_dlq_payload("feature_engineering", raw, history, str(e)))
            return OfferResult(memberId=raw.memberId, offer=settings.DEFAULT_OFFER, status=ResponseStatus.DEGRADED)

    # Predictions
    async with obs.time_stage("prediction"):
        try:
            predictions = await prediction_client.predict(features)
            obs.log_info("predictions_received", memberId=raw.memberId, predictions=predictions.dict())
        except Exception as e:
            predictions = None
            obs.increment("prediction_errors")
            obs.log_error("prediction_failed", memberId=raw.memberId, error=str(e))
            obs.push_dlq("dlq:prediction_failed", obs.build_dlq_payload("prediction", raw, features, str(e)))
            return OfferResult(memberId=raw.memberId, offer=settings.DEFAULT_OFFER, status=ResponseStatus.DEGRADED)

    # Offer assignment
    async with obs.time_stage("offer_assignment"):
        try:
            offer = await offer_client.assign_offer(predictions)
            obs.log_info("offer_assigned", memberId=raw.memberId, offer=offer)
        except Exception as e:
            offer = settings.DEFAULT_OFFER
            obs.increment("offer_errors")
            obs.log_error("offer_engine_failed", memberId=raw.memberId, error=str(e))
            obs.push_dlq("dlq:offer_failed", obs.build_dlq_payload("offer_assignment", raw, features, str(e)))


    # Persist member data asynchronously if all goes well
    background_tasks.add_task(store_member_data_with_tracking)

    # Flush observability asynchronously
    background_tasks.add_task(obs.flush)

    return OfferResult(memberId=raw.memberId, offer=offer, status=ResponseStatus.SUCCESS)
