"""Fusion Layer & Firewall API routes: unified feed, firewall gate, scenario endpoint."""
import json
from fastapi import APIRouter, Body
from typing import Optional, List
from trustweather.fusion.fusion_engine import MultimodalFusionEngine
from trustweather.fusion.firewall import EmergencyMessageFirewall
from trustweather.ingestion.open_meteo import OpenMeteoConnector
from trustweather.ingestion.replay_connector import ReplayConnector
from trustweather.intelligence.intelligence_engine import DisasterIntelligenceEngine
from trustweather.config import settings

router = APIRouter(prefix="/fusion", tags=["Fusion & Firewall"])

fusion_engine = MultimodalFusionEngine()
firewall = EmergencyMessageFirewall()
intel_engine = DisasterIntelligenceEngine()
weather_connector = OpenMeteoConnector()


@router.post("/firewall/check", summary="Check emergency broadcast through the firewall")
def check_broadcast(payload: dict = Body(...)):
    """
    Pass any emergency message payload through the Emergency Message Firewall.
    Messages with authenticity score < 95% are QUARANTINED and generate a Rumor->Reality card.
    """
    return firewall.process_message(payload)


@router.get("/feed", summary="Get unified emergency intelligence feed")
def get_unified_feed(force_cyclone: bool = True, include_viral_scenario: bool = True):
    """
    Synthesizes the full operational emergency feed:
    - Physical disaster incidents (from Intelligence Engine)
    - Information threats (from Firewall)
    - Rumor->Reality cards
    """
    # Get weather
    weather = weather_connector.fetch(
        latitude=settings.TARGET_LATITUDE,
        longitude=settings.TARGET_LONGITUDE,
        force_cyclone_scenario=force_cyclone,
    )

    # Get citizen reports and run intelligence pipeline
    connector = ReplayConnector()
    feed = connector.fetch(limit=100)
    reports = feed.get("reports", [])
    intel_results = intel_engine.process_raw_reports(reports, weather_telemetry=weather)

    # Optionally add viral scenario broadcast (the fake evacuation video)
    broadcasts = []
    if include_viral_scenario:
        viral_file = settings.SAMPLES_DIR / "viral_evacuation_video.json"
        if viral_file.exists():
            with open(viral_file, "r", encoding="utf-8") as f:
                broadcasts.append(json.load(f))

    # Run fusion
    return fusion_engine.synthesize_emergency_feed(
        intelligence_results=intel_results,
        weather_telemetry=weather,
        emergency_broadcasts=broadcasts,
    )


@router.get("/scenario/cyclone-hyderabad", summary="Run the full Cyclone Hyderabad benchmark scenario")
def run_cyclone_scenario():
    """
    Runs the complete end-to-end Cyclone Hyderabad benchmark:
    - 115mm/hr rainfall, 65km/h gusts
    - 37 citizen reports within 4km of Musi River
    - 8 flood video frames
    - 1 viral fake evacuation broadcast
    Expected: Critical flooding at ~94%+ confidence; viral video QUARANTINED.
    """
    return get_unified_feed(force_cyclone=True, include_viral_scenario=True)

