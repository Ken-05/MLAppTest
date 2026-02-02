import json
import asyncio

class PendingTracker:
    def __init__(self, redis, ttl_seconds: int):
        self.redis = redis
        self.ttl = ttl_seconds

    def _key(self, member_id: str):
        return f"pending:{member_id}"

    async def add(self, member_id: str, transaction_id: str, payload: dict):
        key = self._key(member_id)
        entry = json.dumps({"id": transaction_id, "payload": payload})

        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.rpush(key, entry)
            await pipe.expire(key, self.ttl)
            await pipe.execute()

    async def remove(self, member_id: str, transaction_id: str):
        key = self._key(member_id)
        entries = await self.redis.lrange(key, 0, -1)

        if not entries:
            return

        updated = [
            e for e in entries
            if json.loads(e)["id"] != transaction_id
        ]

        async with self.redis.pipeline(transaction=True) as pipe:
            await pipe.delete(key)
            if updated:
                await pipe.rpush(key, *updated)
                await pipe.expire(key, self.ttl)
            await pipe.execute()

    async def get_all(self, member_id: str):
        key = self._key(member_id)
        entries = await self.redis.lrange(key, 0, -1)
        return [json.loads(e) for e in entries]
