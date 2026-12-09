"""FastAPI application entry point (dashboard-facing API).

This process serves the dashboard. It does NOT collect data - that runs in the
separate `collectors` container so restarting the API never interrupts a feed.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health, national, trust
from app.config import get_settings

settings = get_settings()

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
)
log = logging.getLogger("trustweather.api")


# Attribution required by our sources' terms. The dashboard footer renders this
# list; it lives server-side so there is one place to keep it correct.
SOURCE_ATTRIBUTIONS = [
    {
        "name": "India Meteorological Department (IMD)",
        "detail": "CAP weather warnings",
        "url": "https://mausam.imd.gov.in/",
    },
    {
        "name": "NDMA SACHET",
        "detail": "Official Indian disaster alerts (CAP)",
        "url": "https://sachet.ndma.gov.in/",
    },
    {
        "name": "Open-Meteo",
        "detail": "Weather and flood (GloFAS) data, CC BY 4.0, non-commercial use",
        "url": "https://open-meteo.com/",
    },
    {
        "name": "GDACS",
        "detail": "Global Disaster Alert and Coordination System",
        "url": "https://www.gdacs.org/",
    },
    {
        "name": "GDELT Project",
        "detail": "News article index (DOC 2.0 API)",
        "url": "https://www.gdeltproject.org/",
    },
    {
        "name": "USGS",
        "detail": "Earthquake feed",
        "url": "https://earthquake.usgs.gov/",
    },
    {
        "name": "HumAID (QCRI)",
        "detail": "Disaster tweet dataset, CC BY-NC - replay mode only",
        "url": "https://crisisnlp.qcri.org/humaid_dataset",
    },
    {
        "name": "India district boundaries",
        "detail": "datta07/INDIAN-SHAPEFILES (mostly 2019 boundaries)",
        "url": "https://github.com/datta07/INDIAN-SHAPEFILES",
    },
]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup/shutdown hooks (the modern replacement for @app.on_event)."""
    log.info("TrustWeather API starting (env=%s)", settings.app_env)
    yield
    log.info("TrustWeather API shutting down")


def create_app() -> FastAPI:
    app = FastAPI(
        lifespan=lifespan,
        title="TrustWeather - Disaster Intelligence Engine",
        description=(
            "Ingestion, classification, deduplication, geolocation, clustering "
            "and state confidence scoring for disasters across India."
        ),
        version=health.APP_VERSION,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(national.router)
    app.include_router(trust.router)

    @app.get("/api/attributions", tags=["meta"])
    def attributions() -> dict:
        """Source credits rendered in the dashboard footer."""
        return {"attributions": SOURCE_ATTRIBUTIONS}

    return app


app = create_app()
