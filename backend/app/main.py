import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic_settings import BaseSettings

from app.db import Stores
from app.models import IncidentDetail, SignalIn, StatusUpdateIn, WorkItemOut, WorkItemStatus
from app.rate_limit import TokenBucketRateLimiter
from app.worker import SignalProcessor
from app.workflow import WorkItemState, WorkflowError


class Settings(BaseSettings):
    postgres_dsn: str = "postgresql://ims:ims@localhost:5432/ims"
    mongo_dsn: str = "mongodb://localhost:27017"
    redis_dsn: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    rate_limit_per_second: int = 250
    rate_limit_burst: int = 1000


settings = Settings()
stores = Stores(settings.postgres_dsn, settings.mongo_dsn, settings.redis_dsn)
processor = SignalProcessor(stores)
rate_limiter = TokenBucketRateLimiter(settings.rate_limit_per_second, settings.rate_limit_burst)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await stores.connect()
    await processor.start()
    yield
    await processor.stop()
    await stores.close()


app = FastAPI(title="Incident Management System", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok", "queue_depth": processor.queue.qsize(), "time": datetime.now(timezone.utc)}


@app.post("/api/signals", status_code=status.HTTP_202_ACCEPTED)
async def ingest_signal(signal: SignalIn, request: Request):
    client = request.client.host if request.client else "unknown"
    if not rate_limiter.allow(client):
        raise HTTPException(status_code=429, detail="rate limit exceeded")
    accepted = await processor.enqueue(signal)
    if not accepted:
        raise HTTPException(status_code=503, detail="ingestion queue is full; retry with backoff")
    return {"accepted": True, "queue_depth": processor.queue.qsize()}


@app.get("/api/incidents", response_model=list[WorkItemOut])
async def list_incidents():
    cached = await _cached_incidents()
    if cached:
        return cached
    async with stores.pg.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT * FROM work_items
            WHERE status <> 'CLOSED'
            ORDER BY CASE severity WHEN 'P0' THEN 0 WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3 END,
                     updated_at DESC
            LIMIT 100
            """
        )
    return [dict(row) for row in rows]


@app.get("/api/incidents/{incident_id}", response_model=IncidentDetail)
async def get_incident(incident_id: UUID):
    incident = await _get_incident(incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="incident not found")
    signals = []
    async for doc in stores.raw_signals.find({"work_item_id": str(incident_id)}).sort("timestamp", -1).limit(250):
        doc["_id"] = str(doc["_id"])
        signals.append(doc)
    async with stores.pg.acquire() as conn:
        rca = await conn.fetchrow("SELECT * FROM rca_records WHERE work_item_id = $1", incident_id)
    return {"incident": incident, "raw_signals": signals, "rca": dict(rca) if rca else None}


@app.patch("/api/incidents/{incident_id}/status", response_model=WorkItemOut)
async def update_status(incident_id: UUID, update: StatusUpdateIn):
    async with stores.pg.acquire() as conn:
        async with conn.transaction():
            current = await conn.fetchrow("SELECT * FROM work_items WHERE id = $1 FOR UPDATE", incident_id)
            if not current:
                raise HTTPException(status_code=404, detail="incident not found")
            try:
                WorkItemState(WorkItemStatus(current["status"])).validate_transition(update.status, update.rca)
            except WorkflowError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            mttr_seconds = current["mttr_seconds"]
            if update.status == WorkItemStatus.CLOSED:
                assert update.rca is not None
                mttr_seconds = int((update.rca.end_time - update.rca.start_time).total_seconds())
                await conn.execute(
                    """
                    INSERT INTO rca_records(work_item_id, start_time, end_time, root_cause_category, fix_applied, prevention_steps)
                    VALUES ($1, $2, $3, $4, $5, $6)
                    ON CONFLICT (work_item_id) DO UPDATE SET
                      start_time = EXCLUDED.start_time,
                      end_time = EXCLUDED.end_time,
                      root_cause_category = EXCLUDED.root_cause_category,
                      fix_applied = EXCLUDED.fix_applied,
                      prevention_steps = EXCLUDED.prevention_steps
                    """,
                    incident_id,
                    update.rca.start_time,
                    update.rca.end_time,
                    update.rca.root_cause_category,
                    update.rca.fix_applied,
                    update.rca.prevention_steps,
                )

            row = await conn.fetchrow(
                """
                UPDATE work_items
                SET status = $2, updated_at = now(), mttr_seconds = $3
                WHERE id = $1
                RETURNING *
                """,
                incident_id,
                update.status.value,
                mttr_seconds,
            )
    incident = dict(row)
    if update.status == WorkItemStatus.CLOSED:
        await stores.remove_cached_incident(str(incident_id))
    else:
        await stores.cache_incident(incident)
    return incident


async def _get_incident(incident_id: UUID):
    async with stores.pg.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM work_items WHERE id = $1", incident_id)
    return dict(row) if row else None


async def _cached_incidents():
    if not stores.redis:
        return []
    ids = await stores.redis.zrange("dashboard:severity", 0, 99)
    if not ids:
        return []
    values = await stores.redis.hmget("dashboard:incidents", ids)
    return [json.loads(value) for value in values if value]
