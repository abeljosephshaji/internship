import asyncio
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from tenacity import retry, stop_after_attempt, wait_exponential

from app.alerting import AlertStrategyFactory
from app.db import Stores
from app.models import SignalIn


@dataclass
class DebounceWindow:
    work_item_id: str
    expires_at: float


class Metrics:
    def __init__(self) -> None:
        self.accepted = 0
        self.processed = 0
        self.rejected = 0


class SignalProcessor:
    def __init__(self, stores: Stores, queue_size: int = 50_000, debounce_seconds: int = 10) -> None:
        self.stores = stores
        self.queue: asyncio.Queue[SignalIn] = asyncio.Queue(maxsize=queue_size)
        self.debounce_seconds = debounce_seconds
        self.metrics = Metrics()
        self._debounce: dict[str, DebounceWindow] = {}
        self._locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._tasks: list[asyncio.Task] = []

    async def start(self, workers: int = 4) -> None:
        self._tasks = [asyncio.create_task(self._run_worker(i)) for i in range(workers)]
        self._tasks.append(asyncio.create_task(self._print_metrics()))

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def enqueue(self, signal: SignalIn) -> bool:
        try:
            self.queue.put_nowait(signal)
        except asyncio.QueueFull:
            self.metrics.rejected += 1
            return False
        self.metrics.accepted += 1
        return True

    async def _run_worker(self, worker_id: int) -> None:
        while True:
            signal = await self.queue.get()
            try:
                await self._process_signal(signal)
                self.metrics.processed += 1
            finally:
                self.queue.task_done()

    async def _process_signal(self, signal: SignalIn) -> None:
        raw_id = await self._store_raw_signal(signal, None)
        async with self._locks[signal.component_id]:
            now = asyncio.get_running_loop().time()
            window = self._debounce.get(signal.component_id)
            if window and window.expires_at > now:
                work_item_id = window.work_item_id
                incident = await self._increment_work_item(work_item_id, signal)
            else:
                incident = await self._create_work_item(signal)
                work_item_id = str(incident["id"])
                self._debounce[signal.component_id] = DebounceWindow(
                    work_item_id=work_item_id,
                    expires_at=now + self.debounce_seconds,
                )
            await self.raw_link(raw_id, work_item_id)
            await self.stores.cache_incident(incident)
            await self._upsert_aggregation(signal, incident["severity"])

    @retry(wait=wait_exponential(multiplier=0.1, max=2), stop=stop_after_attempt(3))
    async def _store_raw_signal(self, signal: SignalIn, work_item_id: str | None) -> Any:
        payload = signal.model_dump(mode="json")
        payload["work_item_id"] = work_item_id
        result = await self.stores.raw_signals.insert_one(payload)
        return result.inserted_id

    @retry(wait=wait_exponential(multiplier=0.1, max=2), stop=stop_after_attempt(3))
    async def raw_link(self, raw_id: Any, work_item_id: str) -> None:
        await self.stores.raw_signals.update_one({"_id": raw_id}, {"$set": {"work_item_id": work_item_id}})

    @retry(wait=wait_exponential(multiplier=0.1, max=2), stop=stop_after_attempt(3))
    async def _create_work_item(self, signal: SignalIn) -> dict[str, Any]:
        decision = AlertStrategyFactory.for_signal(signal).decide(signal)
        async with self.stores.pg.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO work_items(component_id, component_type, severity, status, start_time)
                VALUES ($1, $2, $3, 'OPEN', $4)
                RETURNING *
                """,
                signal.component_id,
                signal.component_type.upper(),
                decision.severity.value,
                signal.timestamp,
            )
        print(
            f"ALERT severity={decision.severity} route={decision.route} "
            f"component={signal.component_id} escalation={decision.escalation_minutes}m"
        )
        return dict(row)

    @retry(wait=wait_exponential(multiplier=0.1, max=2), stop=stop_after_attempt(3))
    async def _increment_work_item(self, work_item_id: str, signal: SignalIn) -> dict[str, Any]:
        async with self.stores.pg.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE work_items
                SET signal_count = signal_count + 1, updated_at = now()
                WHERE id = $1
                RETURNING *
                """,
                work_item_id,
            )
        return dict(row)

    async def _upsert_aggregation(self, signal: SignalIn, severity: str) -> None:
        bucket = signal.timestamp.replace(second=0, microsecond=0)
        async with self.stores.pg.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO incident_aggregations(bucket_minute, component_type, severity, signal_count)
                VALUES ($1, $2, $3, 1)
                ON CONFLICT (bucket_minute, component_type, severity)
                DO UPDATE SET signal_count = incident_aggregations.signal_count + 1
                """,
                bucket,
                signal.component_type.upper(),
                severity,
            )

    async def _print_metrics(self) -> None:
        last = 0
        while True:
            await asyncio.sleep(5)
            delta = self.metrics.processed - last
            last = self.metrics.processed
            print(
                f"IMS throughput={delta / 5:.2f} signals/sec "
                f"queue_depth={self.queue.qsize()} accepted={self.metrics.accepted} "
                f"processed={self.metrics.processed} rejected={self.metrics.rejected}",
                flush=True,
            )
