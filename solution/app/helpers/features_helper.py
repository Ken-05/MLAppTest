import asyncio
from solution.app.services.feature_engine import FeatureEngine
from solution.app.observability.collector import ObservabilityCollector

"""
Helper for feature engineering orchestration.
Offloads CPU-intensive NumPy calculations to a separate thread to prevent 
blocking the FastAPI event loop.
"""
async def compute_features(raw, history, obs: ObservabilityCollector):
    async with obs.time_stage("feature_engineering"):
        try:
            # prevent event loop starvation because of synchronous numpy operations
            features = await asyncio.to_thread(FeatureEngine.compute_features, raw, history) # offload to worker thread in thread pool
            obs.log_info("features_computed", memberId=raw.memberId, features=features.dict())
            return features
        except Exception as e:
            obs.increment("feature_engineering_errors")
            obs.log_error("feature_engineering_failed", memberId=raw.memberId, error=str(e))
            obs.push_dlq("dlq:feature_engineering_failed", obs.build_dlq_payload("feature_engineering", raw, history, str(e)))
            return None
