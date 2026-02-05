from solution.app.observability.collector import ObservabilityCollector
from solution.app.config import settings

"""
Helper for orchestrating the final offer assignment.
Handles communication with the Offer Service and provides a fallback 
mechanism (Default Offer) if the assignment logic fails.
"""
async def assign_offer(raw, features, predictions, offer_client, obs: ObservabilityCollector):
    async with obs.time_stage("offer_assignment"):
        try:
            offer = await offer_client.assign_offer(predictions)

            obs.log_info("offer_assigned", memberId=raw.memberId, offer=offer)
            return offer
        except Exception as e:
            obs.increment("offer_errors")
            obs.log_error("offer_engine_failed", memberId=raw.memberId, error=str(e))
            obs.push_dlq("dlq:offer_failed", obs.build_dlq_payload("offer_assignment", raw, features, str(e)))
            return settings.DEFAULT_OFFER
