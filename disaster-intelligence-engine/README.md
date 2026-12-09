# TrustWeather — Disaster Intelligence Engine

An AI platform for India that works out what is actually happening during disasters
(floods, cyclones, heavy rain, heatwaves) and which information about them can be
trusted. Coverage is all 28 states and 8 union territories; the main view is a
state-wise national dashboard.

This project combines a national weather/event overview with a limited integration of
the main branch's experimental text and media models. It is a research prototype, not
an operational warning service; the live ingestion, demo replay, text triage, and media
review paths are kept distinct.

**Status: functional research prototype** — the dashboard requests current
representative weather readings for all 36 states/UTs, reads the configured IMD CAP RSS
and GDACS feeds, classifies submitted report text with the main-branch research model,
displays the bundled Hyderabad replay, and runs experimental image/video-frame and
audio models. The separate background collector is still idle; live sources are
fetched when the dashboard is refreshed.

---

## Requirements

| Tool | Version | Notes |
|---|---|---|
| Python | 3.11 | required for the API and tests |
| Node | 22 | required for the React dashboard |
| Docker Desktop | current | optional; required only for the PostgreSQL/PostGIS stack |

## Quick start (Windows, API and dashboard without Docker)

The national overview and media-analysis endpoints work without a database. The
database-backed readiness check remains degraded if PostgreSQL/PostGIS is not running.

Terminal 1:

```powershell
Set-Location disaster-intelligence-engine
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
Set-Location disaster-intelligence-engine\frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

Open http://localhost:5173. Live source cards report unavailable/error states rather
than substituting demo data. The first Python install downloads PyTorch and OpenCV and
can take several minutes.

### Demonstrate the prototype

1. Select **Refresh sources**. The weather table requests one current Open-Meteo reading
   near each state/UT capital. The IMD CAP feed status is shown independently.
2. Select **Load synthetic replay**. The Hyderabad incident and its 42 bundled reports
   are explicitly labelled simulated/replay and have no incident-confidence score.
3. Use **Citizen-report text triage** to classify a sample report. The text is not
   stored; the model score is explicitly uncalibrated.
4. Select **Run bundled audio demo** to run the synthetic WAV through the audio checkpoint.
5. To demonstrate file upload, use
   `backend\trustweather\data\samples\audio\evacuate_city_fake.wav` or
   `backend\trustweather\data\samples\images\flood_frame_1.jpg`. Results are model
   signals for human review, not determinations that real-world media is fake.
6. To inspect the API, open http://localhost:8000/docs.

### Run the database-backed stack (optional)

Requires Docker Desktop with the WSL 2 backend on Windows.

```powershell
Set-Location disaster-intelligence-engine
Copy-Item .env.example .env
# Edit POSTGRES_PASSWORD in .env before exposing the database.
docker compose up -d --build
```

Then check:

| What | Where |
|---|---|
| API liveness | http://localhost:8000/health |
| API readiness (DB + PostGIS) | http://localhost:8000/api/health |
| Interactive API docs | http://localhost:8000/docs |
| Dashboard | http://localhost:5173 |

With the optional database stack running, `/api/health` reports database and PostGIS
readiness. The national dashboard shows each external source's status separately.

```powershell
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
| `collectors` | — | separate background process; currently idle |
| `frontend` | 5173 | React + Vite dashboard |

The `collectors` container is separate so it can later run independently of the API.
It currently registers zero jobs; this prototype fetches live data on dashboard refresh.

## Running database-backed services without Docker

This option requires a PostgreSQL 16 + PostGIS 3.4 server already running locally.
For the API and dashboard prototype without a database, use the Windows quick start
above instead.

```powershell
Set-Location disaster-intelligence-engine
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend\requirements.txt

# Set DATABASE_URL to the local PostgreSQL/PostGIS instance.
$env:DATABASE_URL = 'postgresql+psycopg://user:password@localhost:5432/trustweather'
Set-Location backend
..\.venv\Scripts\python -m alembic upgrade head
..\.venv\Scripts\python -m uvicorn app.main:app --reload
```

```powershell
Set-Location disaster-intelligence-engine\frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

## Tests

```powershell
.\.venv\Scripts\python -m pytest tests -q
```

Tests cover the schema contract, 36-state/UT coverage, feed normalization, replay
labelling, and media-upload behavior. They do not require a live database or network.

## Prototype endpoints

| Endpoint | Behavior |
|---|---|
| `GET /api/national/states` | Lists all 28 states and 8 UTs with representative capital-area coordinates. |
| `GET /api/national/dashboard` | Fetches current Open-Meteo readings, configured IMD CAP RSS items, and GDACS event references affecting India. Each source reports status and errors independently. |
| `GET /api/national/dashboard?demo=true` | Adds the clearly labelled synthetic Hyderabad replay without mixing it with live source records. |
| `GET /api/national/demo/scenario` | Returns the bundled replay report data, marked `is_replay` and `is_mock`. |
| `POST /api/national/triage` | Classifies one report with the experimental main-branch text checkpoint. Input is not persisted. |
| `POST /api/trust/analyze` | Analyzes an uploaded image, short video, or WAV using bundled experimental models; uploads are not persisted. |
| `GET /api/trust/demo` | Runs the bundled synthetic audio sample through the audio model. |

Open-Meteo readings are single representative points, not state-wide or district
averages. IMD items are attributed to the configured feed; items without an unambiguous
state match remain unmapped. This prototype does not continuously collect data, infer
that a disaster is confirmed, issue alerts, or automatically label a claim fake.

## Model and demo limitations

The text, image/video, and audio checkpoints are copied from the main branch and were
trained on synthetic/demo material. Their outputs are experimental signals, have not
been validated for real-world classification or deepfake decisions, and must not
trigger or suppress emergency alerts. A bundled media example may not receive its
intended label from the model. In a smoke check, the bundled synthetic evacuation WAV
was not flagged as synthetic, while a flood photo produced a high manipulation signal.
This illustrates why the result remains a human-review signal, not a verdict. The
report and media examples are simulated; authority identity and signed-alert
verification are not implemented in this prototype.

The React UI is connected to these prototype endpoints. The separate PostGIS collector
service still registers zero jobs; continuous collection, district polygons,
geospatial incident clustering, calibrated state confidence, and a production trust
integration remain future work.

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

The current dashboard uses the configured Open-Meteo, IMD CAP RSS, and GDACS endpoints.
Check each provider's current access terms, attribution rules, and usage limits before
deployment. A source outage is displayed as unavailable rather than replaced with
synthetic data.

- **IMD** — CAP feed references, subject to the configured endpoint and actual feed contents
- **NDMA SACHET** — official Indian disaster alerts (ETag caching is mandatory)
- **Open-Meteo** — forecast and flood/GloFAS data — CC BY 4.0, non-commercial,
  under 10,000 calls/day
- **GDACS** — global event references filtered to events listing India as an affected country
- **GDELT** — Indian disaster news
- **USGS** — earthquake feed
- **HumAID (QCRI)** — disaster tweet dataset, CC BY-NC, **replay mode only**
- **District boundaries** — datta07/INDIAN-SHAPEFILES

Attributions are served from `/api/attributions` and rendered in the dashboard footer.

Replayed or mock data is flagged `is_replay` / `is_mock` in the database and labelled in
the UI. It is never presented as live.

> This is a student research project. It is **not** an official source of disaster
> warnings. For official alerts, use IMD and NDMA directly.
