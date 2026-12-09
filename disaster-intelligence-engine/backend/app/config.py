"""Application settings, loaded from environment / .env.

Everything configurable lives here so no URL, interval or credential is
hard-coded in a collector. Phase 1 collectors read their endpoints from these
fields, which is what keeps the "never invent an endpoint" rule enforceable:
if a URL is not in .env, the collector cannot run.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # tolerate frontend-only vars sharing the same .env
    )

    # ---------- App ----------
    app_env: str = "dev"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # ---------- Database ----------
    # Default targets the compose service name "db".
    database_url: str = (
        "postgresql+psycopg://trustweather:trustweather@db:5432/trustweather"
    )

    # ---------- Raw response archive ----------
    archive_dir: str = "/data/archive"
    archive_compress_after_days: int = 7

    # ---------- Source endpoints (on-demand prototype requests) ----------
    imd_cap_rss_url: str = "https://cap-sources.s3.amazonaws.com/in-imd-en/rss.xml"
    # SACHET is built but disabled (decision D-014): NDMA issues the CAP feed
    # identifier per agency and we could not obtain one. The collector must check
    # `sachet_enabled` and refuse to run rather than guessing an endpoint.
    sachet_enabled: bool = False
    sachet_cap_xml_url: str = ""
    sachet_identifier: str = ""
    open_meteo_forecast_url: str = "https://api.open-meteo.com/v1/forecast"
    open_meteo_flood_url: str = "https://flood-api.open-meteo.com/v1/flood"
    gdacs_eventlist_url: str = (
        "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"
    )
    gdelt_doc_url: str = "https://api.gdeltproject.org/api/v2/doc/doc"
    usgs_feed_url: str = (
        "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson"
    )

    # ---------- Poll intervals (minutes) ----------
    poll_open_meteo_minutes: int = 180
    poll_imd_cap_minutes: int = 15
    poll_sachet_minutes: int = 10
    poll_gdacs_minutes: int = 60
    poll_gdelt_minutes: int = 60
    poll_usgs_minutes: int = 30

    # ---------- Outbound identity ----------
    http_user_agent: str = "TrustWeather/0.1 (college research project)"

    # ---------- Person A ----------
    trust_engine_url: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Cached so the .env file is parsed once per process."""
    return Settings()
