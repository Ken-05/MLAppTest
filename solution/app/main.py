import time
import asyncio
from fastapi import FastAPI, Request, Response, BackgroundTasks, HTTPException, status
from fastapi.responses import JSONResponse
import httpx
import redis.asyncio as redis
from contextlib import asynccontextmanager

import json
from datetime import datetime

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

def build_dlq_payload(stage: str, raw: TransactionIn, features: MemberFeatures | None, error: str):
    return {
        "stage": stage,
        "error": error,
        "data": raw.dict(),
        "features": features.dict() if features else None,
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


@app.post("/process-transaction", response_model=OfferResult)
async def process_transaction(raw: TransactionIn, request: Request, background_tasks: BackgroundTasks):
    request_id = generate_request_id()
    logger = RequestLogger(app.logger if hasattr(app, "logger") else app, request_id)
    start_total = time.perf_counter()
    response_status = ResponseStatus.SUCCESS
    fetch_status = FetchStatus.SUCCESS
    feature_status = FeatureStatus.SUCCESS
    predict_status = PredictStatus.SUCCESS
    offer_status = OfferStatus.SUCCESS
    redis_timeout = settings.REDIS_TIMEOUT

    async def push_to_dlq_safe(fail_description: str, payload: str):
        try:
            await app.state.redis.lpush(fail_description, payload)
        except Exception as e:
            metrics.increment("dlq_push_failed")
            logger.error("dlq_push_failed", error=str(e), memberId=raw.memberId)


    # async def push_to_dlq(fail_description: str, payload: str):
    #     try:
    #         await app.state.redis.lpush(fail_description, payload)
    #     except Exception as e:
    #         metrics.increment("dlq_push_failed")
    #         background_tasks.add_task(
    #             safe_background_task,
    #             logger.error,
    #             "dlq_push_failed",
    #             error=str(e),
    #             memberId=raw.memberId,
    #             task_name="store_member_data"
    #         )
    #         # background_tasks.add_task(logger.error, "dlq_push_failed", error=str(e), memberId=raw.memberId)


    async def safe_background_task(fn, *args, task_name="background_task", **kwargs):
        try:
            if asyncio.iscoroutinefunction(fn):
                await fn(*args, **kwargs)
            else:
                fn(*args, **kwargs)
        except Exception as e:
            if metrics:
                metrics.increment(f"{task_name}_failed")
            if logger:
                logger.error(f"{task_name}_failed", error=str(e))


    async def store_member_data_with_tracking():
        try:
            await member_client.store_member_data(raw)
            await app.state.pending_tracker.remove(raw.memberId, transaction_id)
        except Exception as e:
            metrics.increment("store_member_data_failed")
            logger.error("store_member_data_failed", error=str(e), memberId=raw.memberId)

            # DLQ failed background task
            await push_to_dlq_safe(
                "dlq:store_member_data_failed",
                json.dumps(build_dlq_payload("store_member_data", raw, None, str(e)))
            )


    # Validation
    if not raw.memberId:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="memberId is required")

    if any([
        raw.lastTransactionPointsBought is None,
        raw.lastTransactionRevenueUsd is None,
        raw.lastTransactionType is None,
        raw.lastTransactionUtcTs is None,
    ]):
        # logger.warning(
        #     "partial_transaction_data",
        #     memberId=raw.memberId,
        #     payload=raw.dict(),
        # )
        background_tasks.add_task(
            safe_background_task,
            logger.warning,
            "partial_transaction_data",
            memberId=raw.memberId,
            payload=raw.dict(),
            task_name="logger_warning"
        )
        # background_tasks.add_task(logger.warning, "partial_transaction_data", memberId=raw.memberId, payload=raw.dict(),)

    # # Idempotency
    # idempotency_key = f"seen:{raw.memberId}:{raw.lastTransactionUtcTs}"
    # if raw.lastTransactionUtcTs and await app.state.redis.exists(idempotency_key):
    #     metrics.increment("duplicates")
    #     return OfferResult(memberId=raw.memberId, offer="duplicate", status="duplicate")
    # if raw.lastTransactionUtcTs:
    #     await app.state.redis.setex(idempotency_key, 300, "1")

    # Idempotency
    try:
        if raw.lastTransactionUtcTs:
            if await asyncio.wait_for(app.state.idempotency.is_duplicate(raw.memberId, raw.lastTransactionUtcTs), timeout=redis_timeout):
                metrics.increment("duplicates")         # in-memory counter
                return OfferResult(memberId=raw.memberId, offer="duplicate", status=ResponseStatus.DUPLICATE)
            await asyncio.wait_for(app.state.idempotency.mark_seen(raw.memberId, raw.lastTransactionUtcTs), timeout=redis_timeout)
    except asyncio.TimeoutError as e:
        metrics.increment("idempotency_timeout")
        background_tasks.add_task(
            safe_background_task,
            logger.error,
            "idempotency_timeout",
            error=str(e),
            memberId=raw.memberId,
            task_name="logger_error"
        )
        # background_tasks.add_task(logger.error, "idempotency_timeout", error=str(e), memberId=raw.memberId)
        return OfferResult(
            memberId=raw.memberId,
            offer=settings.DEFAULT_OFFER,
            status=ResponseStatus.DEGRADED,
        )
    except Exception as e:
        metrics.increment("idempotency_errors")
        background_tasks.add_task(
            safe_background_task,
            logger.error,
            "idempotency_failed",
            error=str(e),
            memberId=raw.memberId,
            task_name="logger_error"
        )
        # background_tasks.add_task(logger.error, "idempotency_failed", error=str(e), memberId=raw.memberId)
        return OfferResult(
            memberId=raw.memberId,
            offer=settings.DEFAULT_OFFER,
            status=ResponseStatus.DEGRADED,
        )


    member_client = MemberDataClient(
        app.state.http, breaker_get=app.state.cb_member_get, breaker_post=app.state.cb_member_post,
        limiter=app.state.limiter
    )
    # member_client = MemberDataClient(
    #     app.state.http, app.state.cb_member, app.state.limiter
    # )
    prediction_client = PredictionClient(
        app.state.http, app.state.cb_prediction, app.state.limiter
    )
    offer_client = OfferClient(
        app.state.http, app.state.cb_offer, app.state.limiter
    )


    transaction_id = f"{raw.memberId}:{raw.lastTransactionUtcTs}"
    await app.state.pending_tracker.add(raw.memberId, transaction_id, raw.dict())


    # Fetch history
    t0 = time.perf_counter()
    try:
        history = await member_client.get_member_data(raw.memberId)
    except Exception as e:
        fetch_status = FetchStatus.FAILED
        history = []  # safe fallback
        background_tasks.add_task(
            safe_background_task,
            logger.error,
            "member_history_fetch_failed",
            status=fetch_status,
            memberId=raw.memberId,
            error=str(e),
            task_name="logger_error"
        )
        # background_tasks.add_task(logger.error, "member_history_fetch_failed", status = fetch_status, memberId=raw.memberId, error=str(e))
        background_tasks.add_task(
            safe_background_task,
            push_to_dlq_safe,
            "dlq:member_history_failed",
            json.dumps(build_dlq_payload("member_history", raw, None, str(e))),
            task_name="dlq_push"
        )
        #background_tasks.add_task(push_to_dlq, "dlq:member_history_failed", json.dumps(build_dlq_payload("member_history", raw, None, str(e))))

        # background_tasks.add_task(
        #     app.state.redis.lpush,
        #     "dlq:member_history_failed",
        #     json.dumps(build_dlq_payload("member_history", raw, None, str(e))),
        # )
        metrics.increment("member_fetch_errors")
    finally:
        fetch_elapsed_ms = (time.perf_counter() - t0) * 1000
        background_tasks.add_task(
            safe_background_task,
            metrics.record_latency,
            "fetch_history",
            fetch_elapsed_ms,
            task_name="metrics_record_latency"
        )
        # background_tasks.add_task(metrics.record_latency, "fetch_history", fetch_elapsed_ms)
        if history:
            background_tasks.add_task(
                safe_background_task,
                logger.log,
                "member_history_fetch_completed",
                status=fetch_status,
                memberId=raw.memberId,
                task_name="logger_log"
            )
            # background_tasks.add_task(logger.log, "member_history_fetch_completed", status=fetch_status, memberId=raw.memberId)

    # metrics.record_latency("fetch_history", (time.perf_counter() - t0) * 1000)

    # Feature engineering
    t1 = time.perf_counter()
    try:
        # prevent event loop starvation because of synchronous numpy operations
        features = await asyncio.to_thread(FeatureEngine.compute_features,raw, history) # offload to worker thread in thread pool
        # features = FeatureEngine.compute_features(raw, history)
    except Exception as e:
        feature_status = FeatureStatus.FAILED
        features = None
        background_tasks.add_task(
            safe_background_task,
            logger.error,
            "feature_engineering_failed",
            status=feature_status,
            memberId=raw.memberId,
            error=str(e),
            task_name="logger_error"
        )
        # background_tasks.add_task(logger.error, "feature_engineering_failed", status=feature_status, memberId=raw.memberId, error=str(e))
        background_tasks.add_task(
            safe_background_task,
            push_to_dlq_safe,
            "dlq:feature_engineering_failed",
            json.dumps(build_dlq_payload("feature_engineering", raw, history, str(e))),
            task_name="dlq_push"
        )
        # background_tasks.add_task(push_to_dlq, "dlq:feature_engineering_failed", json.dumps(build_dlq_payload("feature_engineering", raw, history, str(e))))

        # background_tasks.add_task(
        #     app.state.redis.lpush,
        #     "dlq:feature_engineering_failed",
        #     json.dumps(build_dlq_payload("feature_engineering", raw, history, str(e))),
        # )
        metrics.increment("feature_engineering_errors")
        return OfferResult(
            memberId=raw.memberId,
            offer=settings.DEFAULT_OFFER,
            status=ResponseStatus.DEGRADED,
        )
    finally:
        feature_elapsed_ms = (time.perf_counter() - t1) * 1000
        background_tasks.add_task(
            safe_background_task,
            metrics.record_latency,
            "feature_engineering",
            feature_elapsed_ms,
            task_name="metrics_record_latency"
        )
        # background_tasks.add_task(metrics.record_latency, "feature_engineering", feature_elapsed_ms)
        if features:
            background_tasks.add_task(
                safe_background_task,
                logger.log,
                "features_computed",
                status=feature_status,
                memberId=raw.memberId,
                features=features.dict(),
                task_name="logger_log"
            )
            # background_tasks.add_task(logger.log, "features_computed", status=feature_status, memberId=raw.memberId, features=features.dict())

    # metrics.record_latency("feature_engineering", (time.perf_counter() - t1) * 1000)
    # logger.log("features_computed", features=features.dict())

    # Predictions (parallel)
    t2 = time.perf_counter()
    try:
        predictions = await prediction_client.predict(features)
        # metrics.record_latency("prediction", (time.perf_counter() - t2) * 1000)
        # logger.log("predictions_received", predictions=predictions.dict())
    except Exception as e:
        predictions = None
        predict_status = PredictStatus.FAILED
        background_tasks.add_task(
            safe_background_task,
            logger.error,
            "prediction_failed",
            status = predict_status,
            memberId=raw.memberId,
            error=str(e),
            task_name="logger_error"
        )
        # background_tasks.add_task(logger.error, "prediction_failed", status = predict_status, memberId=raw.memberId, error=str(e))

        # logger.error("prediction_failed", error=str(e))
        background_tasks.add_task(
            safe_background_task,
            push_to_dlq_safe,
            "dlq:prediction_failed",
            json.dumps(build_dlq_payload("prediction", raw, features, str(e))),
            task_name="dlq_push"
        )
        # background_tasks.add_task(push_to_dlq, "dlq:prediction_failed", json.dumps(build_dlq_payload("prediction", raw, features, str(e))))
        # background_tasks.add_task(
        #     app.state.redis.lpush,
        #     "dlq:prediction_failed",
        #     json.dumps(build_dlq_payload("prediction", raw, features, str(e))),
        # )
        metrics.increment("prediction_errors")
        return OfferResult(memberId=raw.memberId, offer=settings.DEFAULT_OFFER, status=ResponseStatus.DEGRADED)
    finally:
        predict_elapsed_ms = (time.perf_counter() - t2) * 1000
        background_tasks.add_task(
            safe_background_task,
            metrics.record_latency,
            "prediction",
            predict_elapsed_ms,
            task_name="metrics_record_latency"
        )
        # background_tasks.add_task(metrics.record_latency, "prediction", predict_elapsed_ms)
        if predictions:
            background_tasks.add_task(
                safe_background_task,
                logger.log,
                "predictions_received",
                status=predict_status,
                memberId=raw.memberId,
                predictions=predictions.dict(),
                task_name="logger_log"
            )
            # background_tasks.add_task(logger.log, "predictions_received", status = predict_status, memberId=raw.memberId, predictions=predictions.dict())

    # Offer assignment
    t3 = time.perf_counter()
    try:
        offer = await offer_client.assign_offer(predictions)
        # metrics.record_latency("offer_assignment", (time.perf_counter() - t3) * 1000)
        # logger.log("offer_assigned", offer=offer)
    except Exception as e:
        offer_status = OfferStatus.FAILED
        background_tasks.add_task(
            safe_background_task,
            logger.error,
            "offer_engine_failed",
            status=offer_status,
            memberId=raw.memberId,
            error=str(e),
            task_name="logger_error"
        )
        # background_tasks.add_task(logger.error, "offer_engine_failed", status=offer_status, memberId=raw.memberId, error=str(e))
        # logger.error("offer_engine_failed", error=str(e))
        background_tasks.add_task(
            safe_background_task,
            push_to_dlq_safe,
            "dlq:offer_failed",
            json.dumps(build_dlq_payload("offer_assignment", raw, features, str(e))),
            task_name="dlq_push"
        )
        # background_tasks.add_task(push_to_dlq, "dlq:offer_failed", json.dumps(build_dlq_payload("offer_assignment", raw, features, str(e))))
        # background_tasks.add_task(
        #     app.state.redis.lpush,
        #     "dlq:offer_failed",
        #     json.dumps(build_dlq_payload("offer_assignment", raw, features, str(e))),
        # )
        metrics.increment("offer_errors")
        offer = settings.DEFAULT_OFFER
        response_status = ResponseStatus.DEGRADED
    finally:
        offer_elapsed_ms = (time.perf_counter() - t3) * 1000
        background_tasks.add_task(
            safe_background_task,
            metrics.record_latency,
            "offer_assignment",
            offer_elapsed_ms,
            task_name="metrics_record_latency"
        )
        # background_tasks.add_task(metrics.record_latency, "offer_assignment", offer_elapsed_ms)
        if offer != settings.DEFAULT_OFFER:
            background_tasks.add_task(
                safe_background_task,
                logger.log,
                "offer_assigned",
                status=offer_status,
                memberId=raw.memberId,
                offer=offer,
                task_name="logger_log"
            )
            # background_tasks.add_task(logger.log, "offer_assigned", status=offer_status, memberId=raw.memberId, offer=offer)

    # Persist member data asynchronously if all goes well
    background_tasks.add_task(store_member_data_with_tracking)

    # background_tasks.add_task(
    #     safe_background_task,
    #     member_client.store_member_data,
    #     raw,
    #     task_name="store_member_data"
    # )
    # background_tasks.add_task(member_client.store_member_data, raw)

    # Final metrics
    total_elapsed_ms = (time.perf_counter() - start_total) * 1000
    background_tasks.add_task(
        safe_background_task,
        metrics.record_latency,
        "total",
        total_elapsed_ms,
        task_name="metrics_record_latency"
    )
    # background_tasks.add_task(metrics.record_latency, "total", total_elapsed_ms)

    # metrics.record_latency("total", (time.perf_counter() - start_total) * 1000)
    metrics.increment("requests")
    background_tasks.add_task(
        safe_background_task,
        logger.log,
        "processed_transaction",
        status=offer_status,
        memberId=raw.memberId,
        offer=offer,
        task_name="logger_log"
    )
    # background_tasks.add_task(logger.log, "processed_transaction", status=offer_status, memberId=raw.memberId, offer=offer)

    return OfferResult(memberId=raw.memberId, offer=offer, status=response_status)
