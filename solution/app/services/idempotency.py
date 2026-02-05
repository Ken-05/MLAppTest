

"""
Service for preventing duplicate transaction processing.
Uses Redis as a distributed lock/cache to track unique (member_id + timestamp) combinations
across multiple worker instances.
"""
class IdempotencyService:
    def __init__(self, redis, ttl_seconds: int):
        self.redis = redis
        self.ttl = ttl_seconds

    async def is_duplicate(self, member_id: str, ts: str) -> bool:
        """ Checks if a transaction for this member+timestamp has already been processed."""
        key = f"seen:{member_id}:{ts}"
        return bool(await self.redis.exists(key))

    async def mark_seen(self, member_id: str, ts: str) -> None:
        """
        Records the transaction key in Redis with an expiration to prevent replay attacks.
        The key is automatically removed after the TTL expires.
        """
        key = f"seen:{member_id}:{ts}"
        await self.redis.setex(key, self.ttl, "1")
