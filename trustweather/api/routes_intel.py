"""Intelligence Engine API routes: ingest feeds, run clustering, fetch incidents."""
import json
from fastapi import APIRouter, Query
from pydantic import BaseModel
from typing import Optional, List
from trustweather.ingestion.open_meteo import OpenMeteoConnector
from trustweather.ingestion.nasa_eonet import NASAEonetConnector
from trustweather.ingestion.gdelt_reliefweb import ReliefWebConnector
from trustweather.ingestion.replay_connector import ReplayConnector
from trustweather.intelligence.intelligence_engine import DisasterIntelligenceEngine
from trustweather.config import settings

router = APIRouter(prefix="/intelligence", tags=["Disaster Intelligence"])

intel_engine = DisasterIntelligenceEngine()
weather_connector = OpenMeteoConnector()
eonet_connector = NASAEonetConnector()
reliefweb_connector = ReliefWebConnector()


@router.get("/weather", summary="Fetch live weather telemetry for target city")
def get_weather(force_cyclone: bool = False):
    """Fetch weather; force_cyclone is an explicitly simulated demo response."""
    return weather_connector.fetch(
        latitude=settings.TARGET_LATITUDE,
        longitude=settings.TARGET_LONGITUDE,
        force_cyclone_scenario=force_cyclone,
    )


@router.get("/events/eonet", summary="Fetch NASA EONET natural disaster events")
def get_eonet_events(limit: int = Query(default=10, ge=1, le=100)):
    return eonet_connector.fetch(limit=limit)


@router.get("/events/reliefweb", summary="Fetch ReliefWeb disaster bulletin reports")
def get_reliefweb_reports(query: str = Query(default="Hyderabad Telangana", max_length=120),
                          limit: int = Query(default=5, ge=1, le=100)):
    return reliefweb_connector.fetch(query=query, limit=limit)


@router.get("/citizen-reports", summary="Fetch bundled reports only in explicit demo mode")
def get_citizen_reports(
    locality: Optional[str] = None,
    event_type: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=500),
    demo: bool = False,
):
    connector = ReplayConnector()
    return connector.fetch(locality=locality, event_type=event_type, limit=limit, include_demo=demo)

@router.post("/analyze", summary="Run full intelligence pipeline on citizen reports")
def analyze_reports(
    force_cyclone: bool = False,
    locality: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    demo: bool = False,
):
    """
    Fetches citizen reports from replay stream, runs the full intelligence pipeline
    (NLP classify → geolocate → deduplicate → cluster → score confidence).
    """
    connector = ReplayConnector()
    feed = connector.fetch(locality=locality, limit=limit, include_demo=demo)
    reports = feed.get("reports", [])

    weather = weather_connector.fetch(
        latitude=settings.TARGET_LATITUDE,
        longitude=settings.TARGET_LONGITUDE,
        force_cyclone_scenario=force_cyclone,
    )

    result = intel_engine.process_raw_reports(reports, weather_telemetry=weather)
    return {
        "weather_telemetry": weather,
        "intelligence_results": result,
    }

