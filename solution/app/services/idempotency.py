class IdempotencyService:
    def __init__(self, redis, ttl_seconds: int):
        self.redis = redis
        self.ttl = ttl_seconds

    async def is_duplicate(self, member_id: str, ts: str) -> bool:
        key = f"seen:{member_id}:{ts}"
        return bool(await self.redis.exists(key))

    async def mark_seen(self, member_id: str, ts: str) -> None:
        key = f"seen:{member_id}:{ts}"
        await self.redis.setex(key, self.ttl, "1")
