# Infrastructure / SRE Intern Assignment Submission

Candidate: Abel

GitHub link: TODO - replace with the actual repository URL after pushing this code to GitHub.

## Project

This repository implements a mission-critical Incident Management System with:

- Async signal ingestion through FastAPI.
- Bounded queue backpressure and rate limiting.
- Debouncing by component ID so noisy bursts create one work item per 10-second window.
- MongoDB raw signal audit log.
- Postgres source of truth for work items, RCA records, workflow state, MTTR, and aggregations.
- Redis dashboard cache for active incidents.
- Strategy pattern for alert routing and severity selection.
- State pattern for workflow transitions.
- RCA-gated incident closure.
- React dashboard with live feed, incident detail, raw signal view, and RCA form.

## Run

```powershell
docker compose up --build
```

Frontend: http://localhost:8080

Backend health: http://localhost:8000/health

Sample data:

```powershell
python scripts/send_sample_events.py http://localhost:8000
```

## Verification

- Backend import check passed with Python 3.13.
- Backend RCA workflow tests passed: `3 passed`.
- Frontend production build passed with Vite.
- Docker Compose config validation passed.
- Docker Compose stack built and ran successfully after starting Docker Desktop.
- `/health` returned `status: ok`.
- Sample outage script sent 120 signals; workers processed 120 signals into 3 debounced incidents.
- Closing without RCA returned HTTP 400; closing with complete RCA succeeded and calculated MTTR.
