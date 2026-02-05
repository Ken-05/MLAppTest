from solution.app.schemas import TransactionIn, MemberData
from solution.app.services.member_client import MemberDataClient
from solution.app.observability.collector import ObservabilityCollector

"""
Helper for retrieving and aggregating member transaction history.
Combines permanent records from the Member Service with temporary 
'pending' transactions stored in Redis to provide a consistent view 
of member state during high-frequency events.
"""
async def fetch_member_history(raw: TransactionIn, member_client: MemberDataClient, pending_tracker, obs: ObservabilityCollector):
    async with obs.time_stage("fetch_history"):
        try:
            history = await member_client.get_member_data(raw.memberId)
            pending = await pending_tracker.get_all(raw.memberId)
            # Merge pending transactions into history
            if pending:
                history += [MemberData(**p["payload"]) for p in pending]
                # history.sort(key=lambda x: x["lastTransactionUtcTs"])
            return history
        except Exception as e:
            obs.increment("member_fetch_errors")
            obs.log_error("member_history_fetch_failed", memberId=raw.memberId, error=str(e))
            obs.push_dlq("dlq:member_history_failed", obs.build_dlq_payload("member_history", raw, None, str(e)))
            return None
