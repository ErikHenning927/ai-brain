import asyncio
import json
import time
from collections import defaultdict
from typing import Any

import redis.asyncio as aioredis

from app.core.config import settings


class NeuralTelemetryBus:
    """Multiplexes real-time neural synapse events per tenant via Redis Pub/Sub + local subscribers."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._redis: aioredis.Redis | None = None

    async def get_redis(self) -> aioredis.Redis | None:
        if self._redis is None:
            try:
                self._redis = aioredis.from_url(settings.redis_url, decode_responses=True)
                await self._redis.ping()
            except Exception:
                self._redis = None
        return self._redis

    async def emit(
        self,
        tenant_id: str,
        event_type: str,
        source_id: str,
        target_id: str | None = None,
        label: str = "",
        detail: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload = {
            "ts": time.time(),
            "tenant_id": tenant_id,
            "event_type": event_type,  # synapse.fire | node.thinking | memory.write | memory.recall | mcp.call | approval.requested
            "source_id": source_id,
            "target_id": target_id,
            "label": label,
            "detail": detail,
            "metadata": metadata or {},
        }
        # Local fan-out for low-latency SSE listeners
        for q in list(self._subscribers.get(tenant_id, set())):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass

        # Persist recent neural activity ring-buffer in Redis Working Memory
        r = await self.get_redis()
        if r is not None:
            try:
                key = f"henning:neural_feed:{tenant_id}"
                await r.lpush(key, json.dumps(payload))
                await r.ltrim(key, 0, 59)
            except Exception:
                pass
        return payload

    async def recent_events(self, tenant_id: str, limit: int = 25) -> list[dict[str, Any]]:
        r = await self.get_redis()
        if r is None:
            return []
        try:
            items = await r.lrange(f"henning:neural_feed:{tenant_id}", 0, limit - 1)
            return [json.loads(i) for i in items]
        except Exception:
            return []

    def subscribe(self, tenant_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subscribers[tenant_id].add(q)
        return q

    def unsubscribe(self, tenant_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers[tenant_id].discard(q)


neural_bus = NeuralTelemetryBus()
