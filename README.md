# TrustWeather — Hyderabad Public Information

TrustWeather is a Hyderabad-first dashboard and API for viewing attributed weather observations, natural-event references, humanitarian reporting, and authenticated citizen submissions. It distinguishes live responses, cached/stale data, unavailable sources, and synthetic demo content. It does **not** make an AI-generated claim a verified emergency alert.

## Current capabilities and limits

- **Weather:** Open-Meteo current conditions and hourly forecast. This is a weather-data service, not an official warning authority.
- **Natural events:** NASA EONET event metadata with event links and reported coordinates. The Hyderabad feed only shows geolocated events within 250 km of the configured city center. NASA describes EONET as a reference/visualization dataset, not an official source for precise spatial or temporal data.
- **News/reports:** ReliefWeb API integration, disabled until a pre-approved `RELIEFWEB_APPNAME` is configured. Report content remains unverified and belongs to its original publisher.
- **Official alerts:** Optional IMD connector. It remains disabled until its subscribed endpoint, API key, bearer token, and approved static egress IP are configured. No IMD alert feed is implied when it is disabled.
- **Citizen reports:** Supabase Auth + PostgREST persistence, owner-scoped access, admin moderation, government-source citation for a “verified” status, and a database audit history. This feature is unavailable until Supabase is configured and migrations are applied.
- **Models:** Bundled datasets and model weights are synthetic/demo artifacts. Experimental model output is not used to verify a claim, classify it as false, or trigger/suppress a public safety alert.
- **Message review:** The firewall keeps unverified messages for human review. Automatic release and keyword-based debunking are intentionally disabled.

An unavailable source returns no made-up substitute. Cached values keep their original provenance and are marked `cached` or `stale`; replay data is only returned in explicit demo mode.

## Quick start

Requires Python 3.11+.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

By default, the application targets Hyderabad (`17.3850, 78.4867`). Review `.env` before exposing the service. Start the API and dashboard in separate terminals:

```powershell
python -m uvicorn trustweather.api.main:app --host 127.0.0.1 --port 8000
```

```powershell
python -m streamlit run trustweather/dashboard/app.py
```

The API is available at `http://127.0.0.1:8000`; interactive documentation is at `/docs`. The dashboard is at `http://localhost:8501`. Without optional credentials, source-health panels show disabled/unavailable states and Supabase report actions return a clear configuration error.

## Environment variables

| Variable | Purpose |
|---|---|
| `TARGET_CITY_NAME`, `TARGET_LATITUDE`, `TARGET_LONGITUDE` | Dashboard and weather target; Hyderabad by default. The bundled locality gazetteer remains Hyderabad-specific. |
| `REQUEST_TIMEOUT_SECONDS`, `MAX_RETRY_ATTEMPTS`, `CACHE_TTL_SECONDS` | Bounded source requests, retries, and freshness period. |
| `CORS_ALLOWED_ORIGINS` | Comma-separated browser origins. Defaults to local Streamlit origins; never set to `*` in deployment. |
| `RELIEFWEB_APPNAME` | Pre-approved ReliefWeb application name. The connector stays disabled if omitted. |
| `IMD_ALERTS_URL` | Exact IMD endpoint enabled for the account. |
| `IMD_API_KEY`, `IMD_API_BEARER_TOKEN` | IMD credentials. The key is bound by IMD to an approved static public server IP. Store only in the server environment. |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY` | Supabase project URL and public anon key. The server verifies each caller’s access token with Supabase Auth and uses that caller token for RLS-protected database access. **Never configure a service-role key.** |
| `OPENWEATHER_API_KEY` | Optional, separate OpenWeather connector; it is not used as a fallback for Open-Meteo. |
| `DEBUG` | Enables demo signing utilities. Keep `false` in deployment. |

`.env` and Streamlit secrets are ignored by Git. Do not put credentials in the dashboard or commit them.

## Source use and attribution

Connectors use permitted APIs only; the application does not scrape websites.

- [Open-Meteo API terms](https://open-meteo.com/en/terms): follow the current attribution, quota, and commercial-use terms. The free endpoint publishes per-IP/application quotas (including minute, hourly, daily, and monthly limits); re-check the terms before deployment or increased traffic. Weather rows link to Open-Meteo and preserve observation and retrieval times.
- [NASA EONET v3 documentation](https://eonet.gsfc.nasa.gov/docs/v3): metadata for natural events, including source links and observation dates where provided. EONET explicitly cautions against treating the dataset as authoritative precise location/time data.
- [ReliefWeb API terms/help](https://reliefweb.int/help/api) and [API documentation](https://apidoc.reliefweb.int/): each request needs an approved `appname`; the published limit is 1,000 calls/day per appname and up to 1,000 results/call. TrustWeather caps its own request size. ReliefWeb redistributes material from original publishers; the dashboard links the report and shows publisher attribution when returned. Respect each publisher’s reuse rights.
- [IMD API portal](https://api.imd.gov.in/public/index.php) and [API reference](https://api.imd.gov.in/public/api_reference.html): access requires an IMD-issued API key and bearer token; the key is tied to a registered static server IP. Configure only an endpoint included in the subscribed account. The application cannot access IMD alerts until these prerequisites are completed.
- Supabase Auth and Postgres Row Level Security control report access. A user can submit and view only their own reports. Admin moderation requires the trusted `app_metadata.role=admin` claim and an RLS policy; do not grant this claim through client-controlled user metadata.

Every source item includes its source/evidence type, URL (or an explicit absence), location when supplied, publication/observation timestamp when supplied, retrieval timestamp, availability/freshness, and verification state. A missing publisher timestamp is shown as missing, not replaced with the retrieval time as if it were the publication time.

## Demo/scenario mode

The dashboard’s **Cyclone Scenario Mode** toggle and API query `?demo=true` / `/fusion/scenario/cyclone-hyderabad` explicitly enable bundled synthetic weather and reports. Outputs are marked `simulated` and are not live information. The ordinary `/fusion/feed`, `/intelligence/weather`, `/intelligence/citizen-reports`, and `/intelligence/analyze` defaults do not load replay reports or synthetic weather.

## Supabase setup and report workflow

1. Create a Supabase project and enable the desired authentication provider.
2. Apply migrations in timestamp order: `supabase/migrations/20261204230000_create_report_pipeline.sql`, then `supabase/migrations/20261207130000_add_report_moderation_history.sql`. Use the Supabase CLI (`supabase db push`) or the SQL editor.
3. Configure `SUPABASE_URL` and `SUPABASE_ANON_KEY` in the server `.env`; do not use `service_role`.
4. Users authenticate with Supabase and provide their **user access token** in the dashboard, or send it as `Authorization: Bearer <user-token>` to the API.
5. Reports are stored as unverified submissions. Admins can update a report’s status and add an HTTPS `.gov.in` source URL plus a timestamp from the last 24 hours. Every status/citation change is appended to `incident_report_history`.

Example:

```powershell
curl.exe -X POST http://127.0.0.1:8000/reports `
  -H "Authorization: Bearer <SUPABASE_USER_ACCESS_TOKEN>" `
  -H "Content-Type: application/json" `
  -d "{\"event_type\":\"flood\",\"description\":\"Water across the road near the underpass.\",\"locality\":\"Madhapur\"}"
```

The API endpoints are `GET/POST /reports`, `GET /reports/{id}/history`, admin-only `GET /reports/admin`, and admin-only `PATCH /reports/{id}/moderation`. Supabase is optional: other public source panels remain usable when report persistence is not configured.

## API overview

| Endpoint | Behavior |
|---|---|
| `GET /health`, `GET /` | Service and target-city status. |
| `GET /fusion/feed` | Filterable source items (`since`, `location`, `event_type`, `source`, `verification_status`) and source health. |
| `GET /intelligence/weather` | Open-Meteo data; `force_cyclone=true` returns a labeled synthetic scenario only. |
| `GET /intelligence/events/eonet` | NASA EONET reference data, or explicit unavailable/stale status. |
| `GET /intelligence/events/reliefweb` | ReliefWeb report metadata, or disabled/unavailable status. |
| `GET /intelligence/citizen-reports?demo=true` | Bundled synthetic reports only when explicitly requested. |
| `GET /fusion/scenario/cyclone-hyderabad` | Explicit synthetic demo feed. |
| `POST /fusion/firewall/check` | Returns an unverified review record; never auto-releases a message. |
| `POST /trust/evaluate` | Evidence inventory; absent media and simulated registry entries do not yield an authenticity verdict. |
| `/reports...` | Authenticated Supabase report workflows described above. |

Demo key generation/signing routes are available only when `DEBUG=true`. Restrict access to `/docs` and administrative routes at the deployment boundary if needed.

## Development and verification

```powershell
python run_tests.py tests/ -v
python -m compileall -q trustweather
```

Tests mock outbound sources and Supabase; they do not depend on network access or live credentials. Connector tests cover normalization, deduplication, explicit simulation, stale/failure states, and cache provenance. Other tests cover API filters, report validation/auth/moderation/history workflows, media no-evidence behavior, and HTML/link safety.

## Deployment and known limitations

- Deploy behind HTTPS and a reverse proxy; set `CORS_ALLOWED_ORIGINS` to the exact browser origins. Use platform secret storage for API keys and tokens. Do not expose debug signing operations or grant admin metadata to users.
- IMD access needs an account, subscribed API endpoint, credentials, and registered static egress IP. No official GHMC/TSDMA feed is currently configured. Until then, the API reports IMD as disabled and advises users to confirm instructions through official channels.
- ReliefWeb is disabled until an approved application name is configured. Open-Meteo and NASA calls can be rate-limited or unavailable; source-health fields disclose the result.
- Supabase account setup, user sign-in, migrations, and trusted admin-role assignment are deployment prerequisites. No local database fallback is included.
- Citizen submissions are unverified and may include incorrect reports. The current schema stores text and optional coordinates but no media upload. Moderation is a human decision; the domain and recency checks do not independently prove a source’s authority or claim accuracy.
- The city gazetteer and default target are Hyderabad. NASA events can be global. No social-network scraping or paid social feed is included.
- Experimental text/image/audio/video classifiers and the bundled synthetic models are research/demo only. Their saved metrics do not represent real-world performance and are not used to decide whether an incident is real or to issue a public alert.
