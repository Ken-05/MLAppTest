from app.services.feature_engine import FeatureEngine

def test_feature_engine_basic():
    history = [
        {"lastTransactionPointsBought": 100, "lastTransactionRevenueUsd": 50, "lastTransactionType": "BUY", "lastTransactionUtcTs": "2024-01-01T00:00:00Z"},
        {"lastTransactionPointsBought": 200, "lastTransactionRevenueUsd": 100, "lastTransactionType": "GIFT", "lastTransactionUtcTs": "2024-01-02T00:00:00Z"},
    ]
    current = {"lastTransactionPointsBought": 300, "lastTransactionRevenueUsd": 150, "lastTransactionType": "REDEEM", "lastTransactionUtcTs": "2024-01-03T00:00:00Z"}


    features = FeatureEngine.compute_features(current, history)


    assert features.AVG_POINTS_BOUGHT == 200
    assert features.AVG_REVENUE_USD == 100
    assert features.PCT_BUY_TRANSACTIONS == 1/3
    assert features.PCT_GIFT_TRANSACTIONS == 1/3
    assert features.PCT_REDEEM_TRANSACTIONS == 1/3