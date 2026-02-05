from solution.app.observability.collector import ObservabilityCollector
from solution.app.services.member_client import MemberDataClient

"""
Orchestrates the permanent storage of transaction data and 
manages the cleanup of the temporary pending buffer.
"""
async def store_member_data_with_tracking(raw, member_client: MemberDataClient, pending_tracker, obs: ObservabilityCollector):
    """
    Performs the final write to the Member Service and removes the record
    from the 'pending' cache. If this fails, the data is pushed to a DLQ
    for manual recovery.
    """
    transaction_id = f"{raw.memberId}:{raw.lastTransactionUtcTs}"
    try:
        await member_client.store_member_data(raw)
        await pending_tracker.remove(raw.memberId, transaction_id)
    except Exception as e:
        obs.increment("store_member_data_failed")
        obs.log_error("store_member_data_failed", memberId=raw.memberId, error=str(e))
        obs.push_dlq("dlq:store_member_data_failed", obs.build_dlq_payload("store_member_data", raw, None, str(e)))

async def cache_member_data_pending(raw, pending_tracker, obs: ObservabilityCollector):
    """
    Cache transaction to redis before writing to the Member Service
    for Consistency and for other requests to use the data pending the
    service write.
    """
    transaction_id = f"{raw.memberId}:{raw.lastTransactionUtcTs}"
    try:
        await pending_tracker.add(raw.memberId, transaction_id, raw.dict())
    except Exception as e:
        obs.increment("pending_tracker_add_failed")
        obs.log_error("pending_tracker_add_failed", memberId=raw.memberId, error=str(e))
        obs.push_dlq("dlq:pending_tracker_failed", obs.build_dlq_payload("pending_tracker", raw, None, str(e)))
