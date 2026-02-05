from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
import numpy as np
from solution.app.schemas import TransactionIn, MemberFeatures, MemberData

"""
Logic for transforming raw transaction history and current event data into 
numerical features for machine learning models. Handles data cleaning, 
time-sorting, and statistical aggregations via NumPy.
"""
class FeatureEngine:
    @staticmethod
    def _safe_float(val: Any, default: float = 0.0) -> float:
        try:
            return float(val) if val is not None else default
        except (ValueError, TypeError):
            return default

    @staticmethod
    def _safe_str(val: Any, default: str = "UNKNOWN") -> str:
        return str(val).upper() if val else default

    @staticmethod
    def sort_transactions_by_time(transactions: List[MemberData], reverse: bool = True) -> List[MemberData]:
        """Ensures history is chronological for correct time-based slicing."""
        def get_timestamp(txn: MemberData):
            ts = txn.lastTransactionUtcTs
            if not ts:
                return datetime.min.replace(tzinfo=timezone.utc)

            try:
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            except (ValueError, TypeError):
                return datetime.min.replace(tzinfo=timezone.utc)

        return sorted(transactions, key=get_timestamp, reverse=reverse)


    @classmethod
    def _days_since(cls, current_txn: TransactionIn, history: List[MemberData]) -> int:
        try:
            if not history or not current_txn.lastTransactionUtcTs:
                return 0

            latest_h = history[-1]

            def to_dt(ts):
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

            curr_dt = to_dt(current_txn.lastTransactionUtcTs)
            prev_dt = to_dt(latest_h.lastTransactionUtcTs)

            delta = curr_dt - prev_dt
            return max(0, delta.days)
        except Exception:
            return 0


    # def _days_since(ts: Optional[str]) -> int:
    #     if not ts:
    #         return 0
    #     try:
    #         dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    #         if dt.tzinfo is None:
    #             dt = dt.replace(tzinfo=timezone.utc)  # assume UTC if missing
    #         delta = datetime.now(timezone.utc) - dt
    #         return max(0, delta.days)
    #     except Exception:
    #         return 0


    @classmethod
    def compute_features(cls, current_txn: TransactionIn, history: List[MemberData]) -> MemberFeatures:
        sorted_history = cls.sort_transactions_by_time(history, reverse=False)
        all_txns = sorted_history + [current_txn]
        n = len(all_txns) or 1

        pts = np.array([cls._safe_float(t.lastTransactionPointsBought) for t in all_txns])
        rev = np.array([cls._safe_float(t.lastTransactionRevenueUsd) for t in all_txns])
        types = np.array([cls._safe_str(t.lastTransactionType) for t in all_txns])

        # Replace any accidental NaNs with 0.0 before doing math
        pts = np.nan_to_num(pts, nan=0.0)
        rev = np.nan_to_num(rev, nan=0.0)

        # Explicitly cast to float() to ensure compatibility with Pydantic/JSON serialization
        return MemberFeatures(
            AVG_POINTS_BOUGHT=float(np.nan_to_num(np.mean(pts), nan=0.0)),
            AVG_REVENUE_USD=float(np.nan_to_num(np.mean(rev), nan=0.0)),
            LAST_3_TRANSACTIONS_AVG_POINTS_BOUGHT=float(np.nan_to_num(np.mean(pts[-3:]), nan=0.0)),
            LAST_3_TRANSACTIONS_AVG_REVENUE_USD=float(np.nan_to_num(np.mean(rev[-3:]), nan=0.0)),
            PCT_BUY_TRANSACTIONS=float(np.count_nonzero(types == "BUY") / n),
            PCT_GIFT_TRANSACTIONS=float(np.count_nonzero(types == "GIFT") / n),
            PCT_REDEEM_TRANSACTIONS=float(np.count_nonzero(types == "REDEEM") / n),
            # DAYS_SINCE_LAST_TRANSACTION=cls._days_since(current_txn.lastTransactionUtcTs),
            DAYS_SINCE_LAST_TRANSACTION=cls._days_since(current_txn, sorted_history),
        )
