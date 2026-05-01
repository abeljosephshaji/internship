import json
from typing import Any
from uuid import UUID

import asyncpg
from motor.motor_asyncio import AsyncIOMotorClient
from redis.asyncio import Redis


CREATE_SCHEMA = """
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE IF NOT EXISTS work_items (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    component_id TEXT NOT NULL,
    component_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL,
    start_time TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    signal_count INTEGER NOT NULL DEFAULT 1,
    mttr_seconds INTEGER
);

CREATE INDEX IF NOT EXISTS idx_work_items_status_severity
    ON work_items(status, severity, updated_at DESC);

CREATE TABLE IF NOT EXISTS rca_records (
    work_item_id UUID PRIMARY KEY REFERENCES work_items(id) ON DELETE CASCADE,
    start_time TIMESTAMPTZ NOT NULL,
    end_time TIMESTAMPTZ NOT NULL,
    root_cause_category TEXT NOT NULL,
    fix_applied TEXT NOT NULL,
    prevention_steps TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS incident_aggregations (
    bucket_minute TIMESTAMPTZ NOT NULL,
    component_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    signal_count INTEGER NOT NULL,
    PRIMARY KEY (bucket_minute, component_type, severity)
);
"""


class Stores:
    def __init__(self, postgres_dsn: str, mongo_dsn: str, redis_dsn: str):
        self.postgres_dsn = postgres_dsn
        self.mongo_dsn = mongo_dsn
        self.redis_dsn = redis_dsn
        self.pg: asyncpg.Pool | None = None
        self.mongo_client: AsyncIOMotorClient | None = None
        self.redis: Redis | None = None

    async def connect(self) -> None:
        self.pg = await asyncpg.create_pool(self.postgres_dsn, min_size=1, max_size=10)
        async with self.pg.acquire() as conn:
            await conn.execute(CREATE_SCHEMA)
        self.mongo_client = AsyncIOMotorClient(self.mongo_dsn)
        await self.raw_signals.create_index([("component_id", 1), ("timestamp", -1)])
        await self.raw_signals.create_index([("work_item_id", 1), ("timestamp", -1)])
        self.redis = Redis.from_url(self.redis_dsn, decode_responses=True)

    async def close(self) -> None:
        if self.redis:
            await self.redis.aclose()
        if self.mongo_client:
            self.mongo_client.close()
        if self.pg:
            await self.pg.close()

    @property
    def raw_signals(self):
        assert self.mongo_client is not None
        return self.mongo_client.ims.raw_signals

    async def cache_incident(self, incident: dict[str, Any]) -> None:
        assert self.redis is not None
        incident_id = str(incident["id"])
        await self.redis.hset("dashboard:incidents", incident_id, json.dumps(_jsonable(incident)))
        await self.redis.zadd("dashboard:severity", {incident_id: _severity_rank(incident["severity"])})

    async def remove_cached_incident(self, incident_id: str) -> None:
        assert self.redis is not None
        await self.redis.hdel("dashboard:incidents", incident_id)
        await self.redis.zrem("dashboard:severity", incident_id)


def _severity_rank(severity: str) -> int:
    return {"P0": 0, "P1": 1, "P2": 2, "P3": 3}.get(severity, 9)


def _jsonable(value):
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, UUID):
        return str(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value
