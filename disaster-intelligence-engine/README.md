# TrustWeather — Disaster Intelligence Engine

An AI platform for India that works out what is actually happening during disasters
(floods, cyclones, heavy rain, heatwaves) and which information about them can be
trusted. Coverage is all 28 states and 8 union territories; the main view is a
state-wise national dashboard.

This repository is **Person B: the Disaster Intelligence Engine** — ingestion, ML
classification, deduplication, geolocation, clustering, state confidence scores and the
dashboard. Person A's Trust Engine (deepfake and source verification) is a separate
project; only a contract-shaped stub exists here.

**Status: Phase 0 complete** — skeleton, database schema, and health checks. No data is
being collected yet; collectors arrive in Phase 1.

---

## Requirements

| Tool | Version | Notes |
|---|---|---|
| Docker Desktop | current | with the WSL 2 backend on Windows |
| Python | 3.11 | only needed to run tests/scripts outside Docker |
| Node | 22 | only needed to run the frontend outside Docker |

## Quick start

```bash
cp .env.example .env          # then edit POSTGRES_PASSWORD
docker compose up -d --build
```

Then check:

| What | Where |
|---|---|
| API liveness | http://localhost:8000/health |
| API readiness (DB + PostGIS) | http://localhost:8000/api/health |
| Interactive API docs | http://localhost:8000/docs |
| Dashboard | http://localhost:5173 |

A healthy system returns `"status": "ok"` from `/api/health` with a non-null
`postgis_version`, and the dashboard shows all four checks green.

```bash
docker compose logs -f collectors   # should report "0 collector jobs registered"
docker compose ps                   # all four services up
docker compose down                 # stop (keeps data)
docker compose down -v              # stop AND delete the database volume
```

### Services

| Service | Port | Purpose |
|---|---|---|
| `db` | 5432 | PostgreSQL 16 + PostGIS 3.4 |
| `api` | 8000 | FastAPI dashboard API; runs migrations on start |
| `collectors` | — | the 24/7 ingestion process, **separate on purpose** |
| `frontend` | 5173 | React + Vite dashboard |

`collectors` is a separate container so the dashboard can be restarted or rebuilt
without interrupting data collection. CAP/SACHET feeds only show recent items, so a
missed window is lost permanently. See `docs/decisions.md` (D-002).

## Running without Docker

```bash
py -3.11 -m venv .venv
./.venv/Scripts/python -m pip install -r backend/requirements.txt

# point DATABASE_URL at localhost instead of the "db" hostname
cd backend
../.venv/Scripts/python -m alembic upgrade head
../.venv/Scripts/python -m uvicorn app.main:app --reload
```

```bash
cd frontend && npm install && npm run dev
```

## Tests

```bash
./.venv/Scripts/python -m pytest tests -q
```

Phase 0 tests check the schema against the shared data contract without needing a
database, so a contract change that the schema misses fails a test.

## Data you have to download by hand

Large or licence-restricted files are **not** committed.

| File | Where from |
|---|---|
| `data/geo/INDIA_DISTRICTS.geojson` | https://github.com/datta07/INDIAN-SHAPEFILES (~77 MB, mostly 2019 boundaries) |
| `docs/sachet_rss_guide.pdf` | the RSS Feed page at https://sachet.ndma.gov.in/ |
| `data/raw/humaid/` | `scripts/download_data.py` (Phase 1) — public, no login |

## Repository layout

```
backend/     FastAPI app
  app/api/          HTTP routers
  app/collectors/   ingestion, runs in its own container (Phase 1)
  app/pipeline/     dedup, geolocation, clustering (Phase 5)
  app/scoring/      state confidence score (Phase 6)
  app/db/           SQLAlchemy models + session
  alembic/          migrations
ml/          training + evaluation, Colab notebooks
frontend/    React dashboard
data/geo/    India district GeoJSON (supplied by hand, gitignored)
data/raw/    downloaded datasets (gitignored)
scripts/     data download and setup
docs/        decisions.md, results.md, api.md
tests/
```

## Configuration

All configuration is in `.env` (template: `.env.example`). Secrets are never committed.

Every data-source URL is a config value rather than a constant in code, so a collector
whose endpoint is not configured simply cannot run — this is how the "never invent an
API endpoint" rule is enforced structurally. `SACHET_CAP_XML_URL` is deliberately empty
by default and must be filled in from a URL confirmed working in a browser.

## Data sources and attribution

All free, no key or account required.

- **IMD** — CAP weather warnings
- **NDMA SACHET** — official Indian disaster alerts (ETag caching is mandatory)
- **Open-Meteo** — forecast and flood/GloFAS data — CC BY 4.0, non-commercial,
  under 10,000 calls/day
- **GDACS** — global disaster alerts (asks to be acknowledged as the source)
- **GDELT** — Indian disaster news
- **USGS** — earthquake feed
- **HumAID (QCRI)** — disaster tweet dataset, CC BY-NC, **replay mode only**
- **District boundaries** — datta07/INDIAN-SHAPEFILES

Attributions are served from `/api/attributions` and rendered in the dashboard footer.

Replayed or mock data is flagged `is_replay` / `is_mock` in the database and labelled in
the UI. It is never presented as live.

> This is a student research project. It is **not** an official source of disaster
> warnings. For official alerts, use IMD and NDMA directly.
