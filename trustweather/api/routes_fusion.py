"""Fusion API routes for attributable source items and explicit demos."""
import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Body, HTTPException, Query

from trustweather.config import settings
from trustweather.fusion.firewall import EmergencyMessageFirewall
from trustweather.fusion.fusion_engine import MultimodalFusionEngine
from trustweather.ingestion.gdelt_reliefweb import ReliefWebConnector
from trustweather.ingestion.imd_alerts import IMDAlertsConnector
from trustweather.ingestion.nasa_eonet import NASAEonetConnector
from trustweather.ingestion.open_meteo import OpenMeteoConnector
from trustweather.ingestion.replay_connector import ReplayConnector
from trustweather.intelligence.intelligence_engine import DisasterIntelligenceEngine

router = APIRouter(prefix="/fusion", tags=["Fusion & Firewall"])
fusion_engine = MultimodalFusionEngine()
firewall = EmergencyMessageFirewall()
intel_engine = DisasterIntelligenceEngine()
weather_connector = OpenMeteoConnector()
eonet_connector = NASAEonetConnector()
reliefweb_connector = ReliefWebConnector()
imd_connector = IMDAlertsConnector()


@router.post("/firewall/check", summary="Hold unverified emergency messages for review")
def check_broadcast(payload: dict = Body(...)):
    return firewall.process_message(payload)


def _matches(item: dict, *, since: Optional[str], location: Optional[str],
             event_type: Optional[str], source: Optional[str],
             verification_status: Optional[str]) -> bool:
    if since:
        try:
            boundary = datetime.fromisoformat(since.replace("Z", "+00:00"))
            if boundary.tzinfo is None:
                boundary = boundary.replace(tzinfo=timezone.utc)
            item_time = item.get("published_at") or item.get("observed_at") or item.get("retrieved_at")
            if not item_time:
                return False
            timestamp = datetime.fromisoformat(str(item_time).replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            if timestamp < boundary:
                return False
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail="since must be an ISO-8601 timestamp")

    if location:
        location_data = item.get("location") or {}
        location_text = " ".join(
            str(value) for value in (
                item.get("locality"),
                location_data.get("name") if isinstance(location_data, dict) else "",
                location_data.get("target_region") if isinstance(location_data, dict) else "",
                item.get("title"),
            ) if value
        )
        if location.casefold() not in location_text.casefold():
            return False
    if event_type and event_type.casefold() not in str(item.get("event_type", "")).casefold():
        return False
    if source and source.casefold() not in str(item.get("source", "")).casefold():
        return False
    if verification_status and verification_status.casefold() != str(
        item.get("verification_status", "unverified")
    ).casefold():
        return False
    return True


@router.get("/feed", summary="Get traceable source items and source health")
def get_unified_feed(
    since: Optional[str] = None,
    location: Optional[str] = None,
    event_type: Optional[str] = None,
    source: Optional[str] = None,
    verification_status: Optional[str] = None,
    demo: bool = False,
):
    """Fetch configured sources; synthetic replay appears only with demo=true."""
    weather = weather_connector.fetch(
        latitude=settings.TARGET_LATITUDE,
        longitude=settings.TARGET_LONGITUDE,
        force_cyclone_scenario=demo,
    )
    eonet = eonet_connector.fetch(limit=50)
    reliefweb = reliefweb_connector.fetch(query=f"{settings.TARGET_CITY_NAME} Telangana", limit=20)
    imd = imd_connector.fetch()

    items = [{
        "id": "weather-current",
        "title": f"Current weather observation — {settings.TARGET_CITY_NAME}",
        "event_type": "weather",
        "evidence_type": "weather_observation",
        "source": weather.get("source"),
        "source_url": weather.get("source_url"),
        "location": weather.get("location"),
        "published_at": None,
        "observed_at": weather.get("observed_at"),
        "retrieved_at": weather.get("retrieved_at"),
        "status": weather.get("status", "unavailable"),
        "availability": weather.get("availability", "unavailable"),
        "is_simulated": bool(weather.get("is_simulated")),
        "is_stale": bool(weather.get("is_stale")),
        "verification_status": "unverified",
        "data": weather.get("current", {}),
        "error": weather.get("error") or weather.get("last_error"),
    }]
    items.extend(NASAEonetConnector.filter_nearby(eonet.get("events", [])))
    items.extend(reliefweb.get("reports", []))
    items.extend(imd.get("alerts", []))

    if demo:
        replay = ReplayConnector().fetch(limit=100, include_demo=True)
        items.extend(replay.get("reports", []))

    filtered_items = [
        item for item in items
        if _matches(
            item,
            since=since,
            location=location,
            event_type=event_type,
            source=source,
            verification_status=verification_status,
        )
    ]

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "target_location": {
            "name": settings.TARGET_CITY_NAME,
            "latitude": settings.TARGET_LATITUDE,
            "longitude": settings.TARGET_LONGITUDE,
        },
        "mode": "simulation" if demo else "live_sources",
        "demo_label": "SIMULATED DEMO DATA — NOT LIVE REPORTS" if demo else None,
        "items": filtered_items,
        "source_health": [
            {
                "source": source_result.get("source"),
                "source_url": source_result.get("source_url"),
                "status": source_result.get("status", "unavailable"),
                "availability": source_result.get("availability", "unavailable"),
                "retrieved_at": source_result.get("retrieved_at"),
                "is_stale": bool(source_result.get("is_stale")),
                "is_simulated": bool(source_result.get("is_simulated")),
                "error": (
                    source_result.get("error")
                    or source_result.get("last_error")
                    or source_result.get("message")
                ),
            }
            for source_result in (weather, eonet, reliefweb, imd)
        ],
        "source_disclaimer": (
            "Open-Meteo provides weather observations but is not the official warning authority; "
            "NASA EONET is natural-event reference data; ReliefWeb articles are not verification. "
            "IMD alerts appear only when its authenticated API is configured. Confirm instructions "
            "with current official agency channels."
        ),
    }


@router.get("/scenario/cyclone-hyderabad", summary="Run an explicitly simulated demo")
def run_cyclone_scenario():
    return get_unified_feed(demo=True)
