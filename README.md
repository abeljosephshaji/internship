# Incident Management System

Mission-critical Incident Management System for high-volume infrastructure signals. The app ingests raw failure events asynchronously, debounces noisy components into work items, stores raw and structured data separately, and gives responders a live dashboard with RCA-gated closure.

> GitHub repository: add your GitHub URL here before final PDF submission.

## Architecture

```mermaid
flowchart LR
  P[Signal Producers] -->|JSON over HTTP| API[FastAPI Ingestion API]
  API --> RL[Token Bucket Rate Limiter]
  RL --> Q[Bounded asyncio.Queue]
  Q --> W[Async Signal Workers]
  W --> M[(MongoDB Raw Signal Audit Log)]
  W --> D[Debounce Window by Component ID]
  D --> PG[(Postgres Work Items + RCA + Aggregations)]
  D --> R[(Redis Dashboard Cache)]
  FE[React Dashboard] --> API
  API --> R
  API --> PG
  API --> M
```

## Stack Choices

- Backend: FastAPI, asyncio, asyncpg, Motor, Redis async client.
- Frontend: React with Vite, served by Nginx in Docker.
- Raw signal sink: MongoDB for high-volume JSON payload audit queries.
- Source of truth: Postgres for transactional work items, RCA records, MTTR, and state transitions.
- Hot path cache: Redis hash/sorted set for active incident dashboard state.
- Aggregations: Postgres minute buckets by component type and severity.

## Run

```powershell
docker compose up --build
```

- Frontend: http://localhost:8080
- Backend health: http://localhost:8000/health
- API docs: http://localhost:8000/docs

Send sample outage traffic:

```powershell
python scripts/send_sample_events.py http://localhost:8000
```

## Backpressure

The ingestion API only accepts a signal after two safeguards pass. First, a token-bucket limiter throttles each client IP to prevent a cascading failure from overwhelming the service. Second, accepted events go into a bounded `asyncio.Queue` sized for bursts. If persistence slows down and the queue fills, the API returns `503` with a retryable error instead of letting memory grow unbounded or crashing the process.

Workers consume the queue concurrently. Debouncing uses a per-component async lock, so 100 signals for the same component inside 10 seconds share one work item while every raw signal is still linked in MongoDB.

## Workflow

Work item states are validated through a small state-pattern module:

`OPEN -> INVESTIGATING -> RESOLVED -> CLOSED`

Closing is rejected unless a complete RCA is supplied. The close operation runs in a Postgres transaction with `FOR UPDATE`, writes or updates the RCA record, calculates MTTR from RCA start/end time, and updates the work item atomically.

## Alerting Strategy

Alert severity and route are selected through strategy classes:

- RDBMS failures: `P0`, DBA primary pager route.
- Queue failures: `P1`, platform pager route.
- Cache failures: `P2`, cache operations route.
- Other failures: severity hint or `P3`, SRE triage route.

## Testing

Run backend unit tests:

```powershell
cd backend
python -m pip install -r requirements.txt
python -m pytest
```

Build frontend:

```powershell
cd frontend
npm install
npm run build
```

## Security and Resilience Notes

- Ingestion rate limiting reduces blast radius from runaway producers.
- CORS is restricted through `CORS_ORIGINS`.
- Status updates use row-level locking to avoid double-close and MTTR races.
- DB writes use exponential-backoff retries.
- `/health` exposes liveness and queue depth.
- Console metrics print every 5 seconds with signals/sec, queue depth, accepted, processed, and rejected counts.

## Repository Layout

```text
backend/      FastAPI service, async worker, workflow, tests
frontend/     React dashboard
sample-data/  Mock outage events
scripts/      Sample traffic sender
docs/         Prompt/spec/plan markdown
```
