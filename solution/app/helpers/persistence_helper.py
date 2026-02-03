# solution/app/helpers/persistence_helper.py
from solution.app.observability.collector import ObservabilityCollector
from solution.app.services.member_client import MemberDataClient


async def store_member_data_with_tracking(raw, member_client: MemberDataClient, pending_tracker, obs: ObservabilityCollector):
    transaction_id = f"{raw.memberId}:{raw.lastTransactionUtcTs}"
    try:
        await member_client.store_member_data(raw)
        await pending_tracker.remove(raw.memberId, transaction_id)
    except Exception as e:
        obs.increment("store_member_data_failed")
        obs.log_error("store_member_data_failed", memberId=raw.memberId, error=str(e))
        obs.push_dlq("dlq:store_member_data_failed", obs.build_dlq_payload("store_member_data", raw, None, str(e)))

async def cache_member_data_pending(raw, pending_tracker, obs: ObservabilityCollector):
    transaction_id = f"{raw.memberId}:{raw.lastTransactionUtcTs}"
    try:
        await pending_tracker.add(raw.memberId, transaction_id, raw.dict())
    except Exception as e:
        obs.increment("pending_tracker_add_failed")
        obs.log_error("pending_tracker_add_failed", memberId=raw.memberId, error=str(e))
        obs.push_dlq("dlq:pending_tracker_failed", obs.build_dlq_payload("pending_tracker", raw, None, str(e)))
