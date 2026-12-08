"""Health endpoints.

Two levels on purpose:
  /health      - liveness. No DB. Used by the container healthcheck, so a DB
                 blip does not make Docker kill and restart the API.
  /api/health  - readiness. Checks the DB, PostGIS, and how many tables exist.
                 This is what the dashboard shows.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Base
from app.db.session import get_db

router = APIRouter()
settings = get_settings()

APP_VERSION = "0.1.0-phase0"

# Derived from the models rather than hard-coded, so adding a table in a later
# phase automatically extends this check instead of silently passing.
EXPECTED_TABLES = frozenset(Base.metadata.tables)


@router.get("/health", tags=["health"])
def liveness() -> dict:
    """Is the process up? Deliberately does not touch the database."""
    return {
        "status": "ok",
        "version": APP_VERSION,
        "time": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/api/health", tags=["health"])
def readiness(db: Session = Depends(get_db)) -> dict:
    """Is the process up *and* able to serve? Checks DB + PostGIS."""
    db_ok = False
    postgis_version: str | None = None
    error: str | None = None
    present: set[str] = set()

    try:
        db.execute(text("SELECT 1"))
        db_ok = True

        # PostGIS is not optional for us: state colouring and point-in-polygon
        # both depend on it, so a missing extension is a hard failure.
        row = db.execute(text("SELECT PostGIS_Lib_Version()")).scalar()
        postgis_version = str(row) if row else None

        # Only our own tables, by name. A raw count of information_schema would
        # also sweep in PostGIS's spatial_ref_sys table and its two views, which
        # tells us nothing about whether OUR migrations actually ran.
        rows = db.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
            )
        ).scalars()
        present = set(rows)
    except Exception as exc:  # surfaced to the dashboard, not swallowed
        error = f"{type(exc).__name__}: {exc}"

    missing = sorted(EXPECTED_TABLES - present)
    schema_ok = db_ok and not missing
    healthy = db_ok and postgis_version is not None and schema_ok

    return {
        "status": "ok" if healthy else "degraded",
        "version": APP_VERSION,
        "env": settings.app_env,
        "time": datetime.now(timezone.utc).isoformat(),
        "database": {
            "connected": db_ok,
            "postgis_version": postgis_version,
            "schema_ok": schema_ok,
            "tables_expected": len(EXPECTED_TABLES),
            "tables_present": len(EXPECTED_TABLES & present),
            "tables_missing": missing,
        },
        "error": error,
        # Phase 1 replaces this with real per-source rows from source_status.
        "sources": [],
    }
