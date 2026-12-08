# TrustWeather: Disaster Intelligence Engine (Person B)

## What this project is
TrustWeather is a final-year college major project: an AI platform for India that works out
what is actually happening during disasters (floods, cyclones, heavy rain, heatwaves) and which
information about them can be trusted. Two students build it:

- Person A (my friend): Trust Engine. Deepfake video/audio detection, metadata checks,
  source verification, digital signatures. NOT built in this repo; only stubs.
- Person B (me): Disaster Intelligence Engine. Ingestion, ML classification, deduplication,
  geolocation, clustering, state confidence scores, and the national dashboard.

Scope is all of India, STATE-WISE: all 28 states and 8 union territories (36 total). The main
view is a state-wise dashboard. Data is collected at finer points (district centroids) and
aggregated up to states. District detail inside a state is a later, optional extra.

## How to work with me
- Work ONE phase at a time (see Phases). Before writing code for a phase, show me a short plan
  and wait for my approval.
- At the end of each phase, stop and tell me: what you built, how to run it, and what I should
  check by hand. Do not start the next phase until I say so.
- I must defend every decision in a viva. For every major choice, add an entry to
  docs/decisions.md (what, why, alternatives considered). Comment ML and scoring code in plain
  English.
- If something is unclear or needs a decision from me, ask instead of guessing.

## Hard rules
- Use ONLY the free, no-signup data sources listed below. Do not add the IMD API (needs IP
  whitelisting), X/Twitter, Reddit, or any source that needs a key, account, or payment.
- Never invent API endpoints or response fields. Before writing a collector, fetch one real
  response and build the parser from it. Save a sample response in tests/fixtures/.
- Any mock or replayed data must carry `is_mock` / `is_replay` flags in the database and be
  visibly labelled in the UI. Never present replayed data as live.
- Secrets go in `.env` (provide `.env.example`). Never commit secrets.
- Respect rate limits and attribution: Open-Meteo free tier is under 10,000 calls/day,
  5,000/hour, 600/minute, non-commercial, CC BY 4.0 attribution. CAP feeds are polled with
  ETag / If-None-Match caching. GDACS asks to be acknowledged as the source. Show all source
  attributions in the dashboard footer. Cache all API responses.
- Do not add paid services or APIs without asking me first.
- This is a year-long project with continuous data collection:
  - Collectors must run unattended 24/7 (Docker Compose with restart policies), separate from the
    dashboard, so the dashboard can be restarted without stopping collection.
  - Archive every raw API response with its fetch time (append-only). Never overwrite history;
    CAP RSS feeds only show recent items, so anything missed is lost.
  - Log gaps: record every failed or skipped fetch so gaps are visible, not silent.
  - Source health: if a source fails repeatedly or its response format changes, mark it as
    failing on the dashboard status panel and log the error. Keep saved sample responses in
    tests/fixtures/ and a test that detects format changes.
  - Backfill where the API allows it (Open-Meteo historical weather, GDACS date ranges) and
    label backfilled rows.
  - Keep storage in check: compress old raw archives; document retention in docs/decisions.md.
  - The system must deploy the same way on my laptop and on a small always-on Linux server.
- ML: fixed train/val/test splits, never tune on test data. Record metrics (macro-F1, per-class
  F1, confusion matrix) in docs/results.md.
- Do not implement Person A's trust engine. Only build stubs that follow the shared contract.

## Tech stack
- Backend: Python 3.11, FastAPI, SQLAlchemy, PostgreSQL + PostGIS, APScheduler, WebSockets
- ML: Hugging Face transformers, sentence-transformers, PyTorch, scikit-learn, imagehash
- Frontend: React + Vite, Leaflet (state choropleth of all 36 states/UTs), Recharts
- Dev: Docker Compose, pytest, git

## Repo layout
```
backend/      FastAPI app, collectors/, pipeline/, scoring/, api/
ml/           training + evaluation scripts, notebooks/ (training may run on Colab GPU)
frontend/     React dashboard
data/raw/     datasets I download manually (gitignored)
data/geo/     India district GeoJSON (I supply); derived state boundaries + centroids
scripts/      data download and setup scripts
docs/         decisions.md, results.md, api.md
tests/
```

## Data sources
All free, no key, no account.

| Source | Use | Notes |
|---|---|---|
| IMD CAP RSS `https://cap-sources.s3.amazonaws.com/in-imd-en/rss.xml` | **PRIMARY official warning source** = the "official confirmation" signal | Parse CAP XML incl. `<area>` (areaDesc/polygon). Verified live 2026-09-10; fixture in tests/fixtures/ |
| Open-Meteo Forecast API | rainfall at district centroids, aggregated to states (max, mean, count of heavy-rain points) | Multiple coordinates per request; poll every 3h max to stay under the daily limit |
| Open-Meteo Flood API (GloFAS) | river discharge at chosen river points | Coordinates must be ON a river; ~5 km resolution |
| GDACS event API `gdacsapi/api/events/geteventlist/SEARCH` | cyclones, floods, earthquakes with red/orange/green alert levels (GeoJSON) | Filter to India; automated, not an official Indian warning |
| GDELT DOC 2.0 API | Indian disaster news (`sourcecountry:IN`) | Space requests out; max 250 records per call |
| USGS earthquake GeoJSON feed | earthquakes in/near India | Optional |
| Social replay | HumAID tweets replayed as a live stream | Configurable speed factor, `is_replay=true` |
| Citizen reports | text + photo + GPS via web form | Our own endpoint |

Every item must be assigned a `state`:
- CAP alerts: from area description/polygon (`<area>` areaDesc, and polygon where present).
- GDACS, USGS, citizen reports: point-in-polygon against the state GeoJSON.
- Open-Meteo: each district centroid is pre-tagged with its state.
- GDELT: one query per state name (e.g. `flood Kerala sourcecountry:IN`), requests spaced out.

The state map is coloured from: official IMD CAP alerts for the state, GDACS alert level,
and Open-Meteo rainfall thresholds. Record the colouring rules in docs/decisions.md.

## Inactive sources (future work, do not build)

**NDMA SACHET.** Not an active source. NDMA issues the CAP feed identifier per
consuming agency and one could not be obtained, so there is no endpoint we are entitled
to call. Decision D-014 in docs/decisions.md. The collector may be written and tested,
but it must refuse to run unless `SACHET_ENABLED=true` and a URL is configured.

Two things are specifically forbidden, because both look like working NDMA sources and
neither is legitimate:
- `sachet.ndma.gov.in/cap_public_website/*` - these are the portal's own internal
  endpoints, not a published feed for third parties. Do not call them.
- `cap-sources.s3.amazonaws.com/in-ndma-en/*` - returns HTTP 200 and looks official,
  but serves CAP demo alerts for Rwanda and Alaska, last updated 2022. Evidence:
  `tests/fixtures/wmo_bucket_in-ndma-en_placeholder_2026-09-10.xml`.

Because SACHET is gone, IMD CAP is the only official Indian warning feed. The
confidence score must therefore record **which** official source confirmed an event
rather than a single `official_alert` boolean, so adding another official source later
is a config change and not a schema migration.

`sachet_alert` stays in the `source_type` list in the shared contract below - that
contract is agreed with Person A and is not changed unilaterally, and keeping the value
costs nothing if SACHET ever becomes available.

## Data files
- `data/geo/INDIA_DISTRICTS.geojson` (I download it, from github.com/datta07/INDIAN-SHAPEFILES,
  mostly 2019 boundaries). Derive state boundaries by dissolving districts on the state field,
  and compute district centroids from it. Handle post-2019 changes: Dadra and Nagar Haveli and
  Daman and Diu merged into one UT in 2020; some states have created new districts since.
- Build a state-name matching table (spelling variants, old names, merged UTs) and let me
  verify it.
- HumAID: write `scripts/download_data.py` that downloads from Hugging Face with the
  `datasets` library into data/raw/humaid/ (public, no login):
  `QCRI/HumAID-all` (tweet_text, class_label; train/validation/test splits) for training, and
  `QCRI/HumAID-events` subset `kerala_floods_2018` (has tweet_id) for replay mode. Tweet IDs
  are Twitter snowflake IDs, so derive each tweet's original timestamp from the ID to replay
  in real order. Licence is non-commercial (CC BY-NC); cite the HumAID paper.
- `docs/sachet_rss_guide.pdf` - kept for reference only; SACHET is not an active source (D-014).

## Shared data contract (agreed with Person A; do not change without asking)

Ingested item:
```json
{
  "id": "uuid",
  "source_type": "imd_warning|sachet_alert|open_meteo|gdelt_news|social_replay|citizen_report",
  "source_name": "string",
  "received_at": "ISO8601 UTC",
  "event_time": "ISO8601 UTC or null",
  "text": "string or null",
  "language": "en|hi|te|bn|ta|...|unknown",
  "media": [{"type": "image|video|audio", "url": "string", "sha256": "string"}],
  "location": {"lat": null, "lon": null, "state": null, "district": null,
               "method": "gps|text_extraction|source_metadata|none"},
  "is_mock": false,
  "is_replay": false,
  "raw": {}
}
```

Added by my pipeline:
```json
{
  "classification": {"label": "string", "confidence": 0.0, "model": "string"},
  "image_classification": {"label": "string", "confidence": 0.0},
  "duplicate_of": "uuid or null",
  "cluster_id": "string or null"
}
```

Trust result from Person A (stub for now at `POST /api/trust/analyze`):
```json
{"item_id": "uuid", "trust_score": 0, "verdict": "trusted|suspicious|fake", "reasons": ["string"]}
```

Incident (my output to the fusion layer and dashboard):
```json
{
  "incident_id": "string", "type": "flood|heavy_rain|cyclone|landslide|heatwave|other",
  "state": "string", "district": "string", "centroid": {"lat": 0.0, "lon": 0.0},
  "confidence": 0.0,
  "evidence": {"imd_warning_level": null, "rainfall_departure_pct": null,
               "unique_reports": 0, "confirmed_images": 0, "news_volume": 0,
               "official_alert": false},
  "first_seen": "ISO8601", "last_updated": "ISO8601"
}
```

## Phases
**Phase 0: Setup.** Repo structure, Docker Compose (Postgres + PostGIS), FastAPI skeleton with
health check, React skeleton, DB schema for the contract, .env.example, README run steps.

**Phase 1: Ingestion.** Collectors for IMD CAP RSS, Open-Meteo forecast and flood,
GDACS, GDELT (USGS optional), citizen report endpoint with image upload, social replay from
HumAID. Scheduler, caching, per-source status table, raw-response archive, gap log.
End of phase: deployment steps for running collectors 24/7 on a small Linux server.

**Phase 2: Dashboard v1.** India map of all 36 states/UTs coloured by official alerts + GDACS + rainfall, a sortable state table, click a state for its
drill-down, metric cards, live incident feed over WebSocket, data-source status panel,
replay/mock labels.

**Phase 3: Text ML.** Baseline DistilBERT on HumAID labels, then a multilingual model
(MuRIL or IndicBERT) for Hindi/Telugu/code-mixed text. Training and eval scripts that run on
Colab, saved model loaded by the backend. A simple labelling tool (CSV in, CSV out) so I can
label my own Indian-language posts.

**Phase 4: Image ML (optional).** Fine-tune EfficientNet/ResNet on a free flood/damage image
dataset I choose (flood/damage/not relevant). Skip if I haven't provided one.

**Phase 5: Dedup, geolocation, clustering.** Embedding cosine similarity for text, perceptual
hashing for images, place-name extraction matched to a district gazetteer, DBSCAN on
location + time. Unit tests for each.

**Phase 6: State confidence score.** Weighted, explainable formula with weights in a config
file; generates and updates incidents. Unit tests. Document the formula in docs/decisions.md.

**Phase 7: Integration.** Trust stub endpoint per contract, "Rumor vs Reality" panel,
fusion inputs exposed at `GET /api/incidents`.

**Phase 8: Demo and evaluation.** Scripted replay scenario (2018 Kerala floods) running
alongside live sources, end-to-end tests, final metrics in docs/results.md.
