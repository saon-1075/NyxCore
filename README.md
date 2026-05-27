# NyxCore

Copyright (c) 2025–present Saon Biswas. All Rights Reserved. See [LICENSE](LICENSE).

A Windows disk management tool that scans your filesystem, classifies files by risk and category, finds duplicates, analyzes startup impact, and lets you safely quarantine and restore files — all without touching anything permanently.

Built with FastAPI + React + Supabase. Targeting Tauri packaging as a standalone desktop app.

---

## What it does

- **File scanner** — walks a directory tree, classifies every file (temp, system, user, suspicious) with a risk score and reasons
- **Duplicate finder** — SHA-256 hash-based duplicate detection, grouped by wasted bytes
- **Startup analyzer** — reads Windows registry and startup folders, scores each entry by impact and risk
- **Quarantine system** — moves files to a vault with checksum verification; restore or purge later
- **Scheduler** — recurring scan jobs (interval / daily / weekly / cron) persisted to Postgres
- **Disk alerts** — threshold-based alerts when a drive exceeds a configured usage %
- **Scan history** — completed scans persisted to Supabase, survives restarts

---

## Stack

| Layer | Tech |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind, Recharts |
| Backend | Python 3.13, FastAPI, asyncpg, APScheduler |
| Database | Supabase (PostgreSQL) |
| Auth / storage | Supabase |

---

## Setup

**Requirements:** Python 3.11+, Node 18+, a Supabase project

### Backend

```bash
python -m venv .venv
.venv\Scripts\activate      # Windows
pip install -r backend/requirements.txt

# Copy and fill in your Supabase Session Pooler URL
cp backend/.env.example backend/.env
```

Start the API:
```bash
cd backend
uvicorn app.api.server:app --port 8000 --reload
```

The server runs migrations automatically on startup — no manual SQL needed.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

---

## Project structure

```
backend/
  app/
    api/          # FastAPI routers, schemas, services, lifespan
    alerts/       # Disk threshold alert store
    classifier/   # Rule-based file classifier
    db/           # asyncpg pool + migrations
    duplicates/   # Hash-based duplicate detector
    quarantine/   # Vault service with checksum verification
    scanner/      # Filesystem walker
    scheduler/    # APScheduler-backed job scheduler
    startup_analyzer/  # Windows registry + startup folder reader
  tests/

frontend/
  src/
    api/          # Axios API clients
    components/   # UI components (charts, cards, layout)
    hooks/        # React Query hooks
    pages/        # Route-level pages
    types/        # Shared TypeScript types
```

---

## Running tests

```bash
cd backend
python -m pytest tests/ -v
```

332 tests, covering classifier rules, quarantine service, startup analyzer, all 7 API routers, rate limiting, and load behaviour.

---

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `SMARTCLEAN_DATABASE_URL` | Yes (for persistence) | Supabase Session Pooler connection string |
| `SMARTCLEAN_VAULT_DIR` | No | Quarantine vault path (default: `~/.smartclean/vault`) |
| `SMARTCLEAN_ALLOWED_ORIGINS` | No | CORS origins (default: localhost:5173) |
| `SMARTCLEAN_MAX_FINDINGS` | No | Max findings per scan response (default: 200) |

---

## Roadmap

- [ ] Tauri packaging (single `.exe` installer)
- [ ] ML-based file classifier (semantic filename + content signals)
- [ ] In-app AI chat (Claude API tool-calling over existing scan endpoints)
- [ ] DuplicateService Postgres persistence
- [ ] Cross-platform support (macOS startup locations)
