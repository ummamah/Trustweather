# tests/fixtures/

Real, unmodified API responses saved with the date they were fetched. Two purposes:

1. Parsers are built from a real response, never from a guess at the schema
   (hard rule in CLAUDE.md).
2. A test compares the live response shape against these, so a source silently
   changing its format is detected instead of quietly breaking ingestion.

Never hand-edit these files. To refresh one, re-fetch and save it under a new date.

| File | Source | Fetched | Status |
|---|---|---|---|
| `imd_cap_rss_2026-09-10.xml` | `https://cap-sources.s3.amazonaws.com/in-imd-en/rss.xml` | 2026-09-10 | **live** — 10 items, real IMD rainfall warnings |
| `wmo_bucket_in-ndma-en_placeholder_2026-09-10.xml` | `https://cap-sources.s3.amazonaws.com/in-ndma-en/rss.xml` | 2026-09-10 | **NOT USABLE** — placeholder, see below |
| `pib_press_releases_modid6_regid3_2026-09-10.xml` | `https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3` | 2026-09-10 | **live but weak** — 20 current items, Hindi only, no pubDate/description |
| `incois_tsunami_past90days_2026-09-10.json` | `https://tsunami.incois.gov.in/itews/DSSProducts/OPR/past90days.json` | 2026-09-10 | **live, public, no key** — 13 events, full timestamps + coordinates |

## Why the `in-ndma-en` file is kept even though it is useless

NDMA has a directory on the same public WMO CAP bucket as IMD, and it returns
HTTP 200, so it looks like a working NDMA/SACHET feed. It is not. Its six items are
the standard CAP demo samples (a flood warning for Musanze, **Rwanda**; a magnitude
7.8 quake in the **Aleutian Islands**) dated 2011-2015, and the file was last modified
in October 2022.

It is kept as evidence so nobody - including a future me - "discovers" this endpoint
again and wires it up as the SACHET source. See docs/decisions.md (D-013).
