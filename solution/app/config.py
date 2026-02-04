from pydantic_settings import BaseSettings
from pydantic import Field

class Settings(BaseSettings):
    MEMBER_DATA_URL: str = Field("http://localhost:8000", env="MEMBER_DATA_URL")
    PREDICTION_URL: str = Field("http://localhost:8001", env="PREDICTION_URL")
    OFFER_URL: str = Field("http://localhost:8002", env="OFFER_URL")

    # HTTP client
    HTTP_TIMEOUT: float = 0.5
    MAX_CONNECTIONS: int = 500
    EXTERNAL_CONCURRENCY_LIMIT: int = 100

    # Redis
    REDIS_URL: str = "redis://localhost:6379"
    REDIS_TIMEOUT: float = 0.2
    IDEMPOTENCY_TTL_SECONDS: int = 300
    MEMBER_CACHE_TTL_SECONDS: int = 300
    DLQ_KEY: str = "dlq:failed"
    PENDING_TTL_SECONDS: int = 600  # 2x max background task time

    # Circuit breaker
    CB_FAILURE_THRESHOLD: int = 5
    CB_RECOVERY_SECONDS: int = 30

    # Defaults
    DEFAULT_OFFER: str = "10% Bonus"

    # Logging
    LOG_LEVEL: str = "INFO"

    class Config:
        env_file = ".env"

settings = Settings()