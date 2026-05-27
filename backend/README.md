# Backend

FastAPI backend for SmartClean. Handles file scanning, classification, duplicate detection, quarantine, scheduler, and startup analysis.

## Running

From the repo root (`.venv` is at root level):

```bash
.venv\Scripts\python -m uvicorn app.api.server:app --port 8000 --reload --app-dir backend
```

Or activate the venv first:

```bash
.venv\Scripts\activate
cd backend
uvicorn app.api.server:app --port 8000 --reload
```

## Environment

Copy `.env.example` to `.env` and set `SMARTCLEAN_DATABASE_URL` to your Supabase Session Pooler URL (not the direct connection — that requires IPv6).

Without a database URL the server starts fine but scheduler, alerts, and scan history are disabled (HTTP 503 on those endpoints).

## Tests

```bash
python -m pytest tests/ -v
```

## API docs

Interactive docs available at http://localhost:8000/docs when running.
