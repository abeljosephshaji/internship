# Prompts, Spec, and Plan

## Source Prompt

Build the Zeotap Infrastructure / SRE Intern assignment for a mission-critical Incident Management System. The first qualification criterion is a running app. The repository must include `/backend` and `/frontend`, Docker Compose setup, markdown documentation, sample data, and a final PDF with a GitHub link.

## Implementation Plan

1. Use FastAPI for async ingestion and workflow APIs.
2. Use Postgres for transactional work items and RCA records.
3. Use MongoDB for raw signal audit payloads.
4. Use Redis for dashboard hot-path state.
5. Use React/Vite for a responsive dashboard with live incident feed, detail view, raw signals, and RCA form.
6. Add rate limiting, bounded queue backpressure, debouncing, retry wrappers for writes, health checks, throughput logs, and tests for RCA validation.

## Non-Functional Additions

- Token-bucket rate limiter on ingestion.
- Bounded async queue to absorb bursts and reject overload cleanly.
- Per-component async locks to prevent race conditions in debouncing.
- Transactional status/RCA updates with row-level locking.
- Retry logic for raw and structured persistence.
- Cached live dashboard state to reduce source-of-truth reads.
