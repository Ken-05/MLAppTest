from solution.app.observability.collector import ObservabilityCollector

"""
Helper for coordinating ML model inference.
Processes engineered features through the Prediction Client to get 
ATS AND RESP scores.
"""
async def predict_for_member(raw, features, prediction_client, obs: ObservabilityCollector):
    async with obs.time_stage("prediction"):
        try:
            predictions = await prediction_client.predict(features)

            obs.log_info("predictions_received", memberId=raw.memberId, predictions=predictions.dict())
            return predictions
        except Exception as e:
            obs.increment("prediction_errors")
            obs.log_error("prediction_failed", memberId=raw.memberId, error=str(e))
            obs.push_dlq("dlq:prediction_failed", obs.build_dlq_payload("prediction", raw, features, str(e)))
            return None
