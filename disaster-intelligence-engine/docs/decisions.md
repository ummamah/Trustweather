# Decision log

Every significant choice, why it was made, and what else was considered.
One entry per decision, newest phase last. I must be able to defend each of these.

---

## Phase 0 — Setup

### D-001 — PostgreSQL + PostGIS as the single datastore
**What:** One PostgreSQL 16 database with the PostGIS 3.4 extension holds everything:
ingested items, the raw response archive, geography, and incidents.

**Why:** The core operation of this project is *"which state is this point in?"*.
PostGIS answers that with `ST_Contains` against real polygons, using a GiST index,
inside the same query that filters by time. Doing it in Python would mean loading
820 district polygons into memory in every process and hand-rolling spatial indexing.
Storing `raw` payloads as `JSONB` in the same database also means a parser bug can be
re-run over archived responses with plain SQL, without a second system.

**Alternatives considered:**
- *SQLite + Shapely* — no concurrent writer story, and the collectors and API are two
  separate processes writing at once. Rejected.
- *MongoDB* — good for the raw JSON, but geospatial joins against state polygons and
  relational integrity between items/media/classifications would both get harder.
- *Postgres + a separate GeoJSON file read at runtime* — avoids the extension, but
  every point-in-polygon becomes an application-level scan. Rejected on performance
  and correctness grounds.

---

### D-002 — Collectors run in a separate container from the API
**What:** `docker-compose.yml` defines `api` and `collectors` as two services from the
same image, with different commands. Both are `restart: unless-stopped`.

**Why:** This is a year-long continuous collection project. Feeds like CAP/SACHET only
publish *recent* items, so anything missed while a process is down is lost permanently.
If collection lived inside the API process, every dashboard code change, every crash in
a React-facing endpoint, and every restart would punch a hole in the data record.
Separating them means the dashboard can be rebuilt freely while collection keeps running.

**Alternatives considered:**
- *APScheduler inside the FastAPI app* — simplest to write, but couples data collection
  to dashboard uptime. Rejected outright given the hard rule about 24/7 collection.
- *System cron on the host* — works, but then the schedule lives outside the repo and
  does not deploy identically on my laptop and on the Linux server.
- *Celery + Redis* — correct at large scale, but adds a broker and a third process type
  for what is currently fewer than ten periodic jobs. Revisit only if needed.

**Verified 2026-09-10:** ran `docker compose restart api`. The API restarted (new start
time 09:06:02) while `tw_collectors` stayed up from 09:04:47 with `RestartCount: 0` and
an unbroken log. This is the demonstration to give in the viva: the dashboard was
replaced without losing a second of collection.

---

### D-003 — Python pinned to 3.11
**What:** Containers use `python:3.11-slim`. A local `.venv` is also built on 3.11
even though this machine's default is Python 3.14.

**Why:** Phases 3–5 depend on `torch`, `transformers`, `sentence-transformers` and
`imagehash`. Those publish prebuilt wheels for 3.11 well before newer Python releases.
On 3.14 several of them would need to build from source or would not install at all.
Pinning avoids the failure landing mid-project when the ML phases start.

**Alternatives considered:** tracking the newest Python — rejected; the ML stack, not
the language, is the binding constraint here.

---

### D-004 — Dependency ranges now, exact pins after first successful build
**What:** `requirements.txt` uses floors with major-version ceilings
(`fastapi>=0.115,<1.0`). Exact versions get frozen into `requirements.lock.txt` after
the first successful Docker build.

**Why:** Guessing exact version numbers from memory risks pinning a release that does
not exist and breaking the build for a reason unrelated to our code. Ranges resolve,
then we lock what actually resolved. The major-version ceilings still prevent a
surprise breaking change from a future release.

**Resolved on 2026-09-10 (local venv, Python 3.11.9):** fastapi 0.141.1,
sqlalchemy 2.0.52, alembic 1.19.2, psycopg 3.3.5, geoalchemy2 0.20.0, pydantic 2.13.5,
shapely 2.1.2, httpx 0.28.1, apscheduler 3.11.3, uvicorn 0.52.4, pytest 8.4.2.

---

### D-005 — Enum-like fields are `VARCHAR` + `CHECK`, not native PostgreSQL `ENUM`
**What:** `source_type`, `location_method`, `verdict`, incident `type` and source
`status` are `VARCHAR` columns with a `CHECK (col IN (...))` constraint. The allowed
values are declared once in `backend/app/db/models.py`.

**Why:** We will add source types as later phases land. Adding a value to a native
`ENUM` needs `ALTER TYPE ... ADD VALUE`, which historically could not run inside a
transaction block and makes migrations awkward. A `CHECK` constraint is dropped and
recreated in an ordinary migration. We keep the database-level guarantee that a typo
like `"citizen_reprot"` is rejected on write, without the migration pain.

**Alternatives considered:**
- *Native `ENUM`* — marginally more compact, materially harder to evolve. Rejected.
- *No constraint at all* — a typo in one collector would silently create a new
  category and quietly corrupt every dashboard aggregate. Rejected.

**Verified 2026-09-10:** inserting `source_type = 'citizen_reprot'` was rejected by
PostgreSQL with `violates check constraint "ck_item_source_type"`.

---

### D-006 — The raw archive is append-only
**What:** `raw_archive` stores every response with its fetch time, URL, HTTP status,
ETag and a SHA-256 of the body. Nothing in the codebase issues `UPDATE` or `DELETE`
against it. Retention is handled by gzipping bodies in place and setting
`is_compressed`, never by deleting rows.

**Why:** The archive is the project's ground truth. If a parser turns out to be wrong
in month eight, we re-parse eight months of stored responses rather than losing that
history. Storing `content_sha256` also lets us detect "HTTP 200 but the content is
byte-identical to last time", which is common on RSS feeds and would otherwise inflate
the item count.

**Retention plan:** bodies over `ARCHIVE_COMPRESS_AFTER_DAYS` (default 7) are gzipped
to the archive volume and the row keeps the path. Rough size estimate to revisit with
real numbers once Phase 1 has run for a week.

---

### D-007 — `(source_name, source_uid)` is a uniqueness key on items
**What:** `items` carries the source's own identifier (CAP `<identifier>`, GDACS
`eventid`, tweet id) and a `UNIQUE (source_name, source_uid)` constraint.

**Why:** RSS/CAP feeds re-serve the same alert on every poll. Without a natural key,
polling IMD every 15 minutes would create 96 copies of one warning per day and every
"unique_reports" count in the confidence score would be meaningless. PostgreSQL treats
`NULL`s as distinct in a unique constraint, which is exactly the behaviour we want:
citizen reports and replayed tweets have no natural key and must never collide.

Note this is *exact* deduplication on the source's own id. Near-duplicate detection
across different sources is a separate problem, handled in Phase 5.

**Verified 2026-09-10:** re-inserting an existing `(source_name, source_uid)` pair was
rejected with `duplicate key value violates unique constraint "uq_item_source_uid"`,
while two rows with a NULL `source_uid` from the same source both inserted successfully.

---

### D-008 — Two health endpoints, not one
**What:** `/health` is liveness and never touches the database. `/api/health` is
readiness and reports DB connectivity, the PostGIS version, and whether every table the
models declare actually exists (`schema_ok` plus a `tables_missing` list). The expected
table names are derived from `Base.metadata`, so a table added in a later phase extends
the check automatically. An earlier version just counted rows in `information_schema`,
which was useless: it also counted PostGIS's own `spatial_ref_sys` table and two views,
so it reported a healthy-looking number whether or not our migrations had run.

**Why:** The Docker healthcheck uses `/health`. If it used a DB-touching endpoint, a
brief database restart would make Docker declare the API unhealthy and restart it too,
turning a small blip into a larger outage. The dashboard uses `/api/health` because a
human does want to know the database is down.

---

### D-009 — Dropping the `ISLAND` feature from the district GeoJSON
**What:** `data/geo/INDIA_DISTRICTS.geojson` has 820 features and 37 distinct values in
the `state` property. One of them is `district: "ISLAND"`, `state: "GUJARAT and DNH & DD
ISLANDS"` — a single feature that is not a real district and whose state value is a
combined label. Excluding it gives exactly 36 states/UTs, which matches 28 + 8.

**Why:** Left in, it would create a 37th bogus "state" on the dashboard map and in every
aggregate. The loader (Phase 1/2) drops it explicitly *and logs that it did*, rather
than filtering silently, so the count is auditable.

**Also noted:** this file already reflects the 2020 merger — Dadra & Nagar Haveli and
Daman & Diu appear as one UT (`DADRA & NAGAR HAVELI & DAMAN & DIU`) with 3 districts,
so no post-2019 correction is needed for that. Districts created after 2019 are still
missing; since we aggregate to state level, that affects district drill-down only.

---

### D-010 — The 77 MB GeoJSON is not committed to git
**What:** `data/geo/*.geojson` is in `.gitignore`. The README documents where to
download it from.

**Why:** A 77 MB binary-ish blob in git history would be in every clone forever and
would push the repo past common size limits. The derived artefacts we actually query
(state polygons, district centroids) live in the database, created by a documented,
repeatable script.

---

### D-011 — Source endpoints live in `.env`, never in code
**What:** Every source URL is a settings field read from `.env`. `SACHET_CAP_XML_URL`
deliberately defaults to empty.

**Why:** It makes the "never invent an API endpoint" rule structurally enforceable
rather than a matter of discipline: a collector whose URL is not configured cannot run.
The SACHET identifier is not printed in the official guide PDF (it appears there only
as a placeholder), so it must be supplied by hand from a URL that has been confirmed
working in a browser.

---

### D-012 — One GiST index per geometry column
**What:** No manual `Index(..., postgresql_using="gist")` is declared on geometry
columns.

**Why:** GeoAlchemy2 already emits a spatial index for every `Geometry` column
automatically (`idx_<table>_geom`). An additional hand-declared one produced two
identical GiST indexes on `items` — the highest-write table in the system — doubling
index maintenance cost on every insert for no read benefit. Caught in Phase 0 by
compiling the models to DDL; there is now a regression test
(`tests/test_schema_contract.py::test_only_one_spatial_index_per_geometry_column`).

**Verified 2026-09-10:** the live database reports exactly four GiST indexes, one per
geometry column (`idx_items_geom`, `idx_states_geom`, `idx_districts_geom`,
`idx_incidents_geom`).

---

### D-013 — SACHET feed is blocked on an agency identifier (open question)
**What:** `SACHET_CAP_XML_URL` is still empty. SACHET is the one source from CLAUDE.md
that is not yet reachable.

**What was investigated (2026-09-10):**
- `docs/sachet_rss_guide.pdf` documents the endpoint as
  `https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=XXXXXXXXXXXX`,
  but prints the identifier only as a literal placeholder. The guide is titled
  *"CAP XML Feed Integration Guide for **Agencies**"*, which suggests the identifier is
  issued per consuming agency rather than being public.
- `sachet.ndma.gov.in/CapFeed` is a Next.js app that renders its feed list client-side.
  All 23 JavaScript chunks loaded by that page were searched: they reference the
  `cap_public_website/` API base (FetchAllAlertDetails, FetchLocationWiseAlerts, and
  others) but contain **no** `FetchXMLFile` call and no identifier value.
- The public WMO CAP mirror bucket `cap-sources.s3.amazonaws.com` was listed. It does
  contain `in-ndma-en/` alongside the working `in-imd-en/`, and `in-ndma-en/rss.xml`
  returns HTTP 200 — but it is a **placeholder**: six CAP demo items (a flood warning
  for Musanze, Rwanda; a magnitude 7.8 Aleutian Islands earthquake) dated 2011-2015,
  last modified October 2022. By contrast `in-imd-en/rss.xml` was last modified the day
  before this check and carries real IMD rainfall warnings.

**Decision:** do **not** wire `in-ndma-en` up as the SACHET source. It would look like
an official NDMA confirmation signal on the dashboard while actually serving Rwandan
and Alaskan test data — precisely the failure mode this project exists to prevent.
Both responses are saved in `tests/fixtures/` as evidence.

**Consequence for the confidence score:** CLAUDE.md treats SACHET as the "official
confirmation" signal. Until an identifier is obtained, that signal comes from IMD CAP
alone. The scoring config (Phase 6) must therefore treat `official_alert` as
*source-attributed*, not a single boolean, so adding SACHET later changes a weight
rather than the schema.

**Open question for me to resolve:** whether to request an agency identifier from NDMA.
Note this may conflict with the hard rule that sources need no key or account — that is
a call for me to make, not to assume.

---

### D-014 — SACHET dropped; IMD CAP is the primary official warning source
**What:** SACHET is no longer an active source. `SACHET_ENABLED=false` and
`SACHET_CAP_XML_URL` is empty; the collector, when written, must refuse to run unless
both are set. CLAUDE.md now lists IMD CAP as the primary official warning feed and
SACHET under "Inactive sources (future work, do not build)".

**Why:** NDMA issues the CAP feed identifier per consuming agency (D-013) and one could
not be obtained, so there is no endpoint we are entitled to call. Two lookalikes are
explicitly forbidden: the portal's internal `cap_public_website/*` endpoints, and the
`in-ndma-en` WMO bucket, which serves 2011-2015 CAP demo alerts for Rwanda and Alaska.

**Consequence — the scoring change this forces:** the confidence score records *which*
official source confirmed an event, not a single `official_alert` boolean. Concretely,
Phase 6 evidence carries `official_sources: ["imd_cap", ...]` with per-source weights in
config. Adding an official source later is then a config edit, not a schema migration.
`sachet_alert` stays in the shared contract's `source_type` list - that contract is
agreed with Person A and is not changed unilaterally.

**Alternatives considered:** requesting an identifier from NDMA (control room
+91-11-26701728, controlroom@ndma.gov.in) - rejected for now, since it conflicts with
the hard rule that sources need no key or account, and a government reply is not
something a project timeline can depend on.

---

### D-015 — Candidate replacement sources investigated (PIB, INCOIS)
Investigated to replace the lost SACHET signal. Neither is built yet.

**INCOIS tsunami bulletins — RECOMMENDED.**
`https://tsunami.incois.gov.in/itews/DSSProducts/OPR/past90days.json`
Verified 2026-09-10: HTTP 200 with plain curl - **no key, no login, no browser
user-agent needed** - `Content-Type: application/json`, `Last-Modified` the same day.
Returns a `FeatureCollection` with 13 events over 90 days; each record has `EVID`,
`ORIGINTIME`, `MAGNITUDE`, `LATITUDE`, `LONGITUDE`, `DEPTH`, `REGIONNAME` and a
`detail` URL. This is a genuinely good fit: real timestamps and coordinates mean it
drops straight into point-in-polygon geolocation, and `EVID` is a natural key for
`source_uid` under D-007. Coverage is the whole Indian Ocean basin (Peru, Indonesia in
the sample), so it needs filtering to India relevance the same way GDACS does. It is an
*automated bulletin*, not an official Indian warning for a specific state, so it should
score as its own evidence type rather than as `official_sources`.
Fixture: `tests/fixtures/incois_tsunami_past90days_2026-09-10.json`.

Note the INCOIS TEWS portal also has `subscriber_login.jsp` and publishes an "RTSP
Services User Guide" for registered service providers. Those subscriber services are
**not** to be used - only the public JSON above, which needs no account.

**PIB press releases — WORKS, BUT WEAK. Recommend not adopting yet.**
`https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3` (this exact URL is printed by
PIB on their own `ViewRss.aspx` page, not guessed).
Verified 2026-09-10: HTTP 200, `Content-Type: text/xml`, valid RSS 2.0, 20 items, and
the content is genuinely current (references to Global Fintech Fest 2026 and Innoprom
India 2026). But four problems make it a poor disaster signal:
1. **No timestamps.** Items contain only `<title>` and `<link>` - no `pubDate` and no
   `<description>`. For a time-sensitive disaster system that is close to disqualifying;
   we could not tell a release from today apart from one from last month without
   fetching each linked page separately.
2. **Hindi only.** `Lang=1` and `Lang=2` return byte-identical Hindi content, so the
   language parameter is ignored. Usable only once the Phase 3 multilingual model lands.
3. **`Regid=1`** (the national feed PIB documents) returns an empty channel, 0 items.
4. **Caching is broken:** the server sends the literal string `ETag: XXXXXXXX`, so
   conditional GETs cannot work and we would poll blind.
Also note PIB is behind Akamai and returns a near-empty shell to a default user-agent;
the feed itself works with plain curl, but the discovery page does not.
Content is general government news, not disaster-specific, so it would need heavy
filtering for very little signal.
Fixture: `tests/fixtures/pib_press_releases_modid6_regid3_2026-09-10.xml`.

**Recommendation:** adopt INCOIS in Phase 1 as a tsunami/large-quake evidence source.
Leave PIB out; revisit only if an "official government statement" signal is still
needed after Phase 6, and then only with a per-item page fetch to recover dates.
