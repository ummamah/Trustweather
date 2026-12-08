"""End-to-end explicit demo test; synthetic output must stay visibly simulated."""
import json

from trustweather.config import settings
from trustweather.fusion.firewall import EmergencyMessageFirewall
from trustweather.fusion.fusion_engine import MultimodalFusionEngine
from trustweather.ingestion.open_meteo import OpenMeteoConnector
from trustweather.ingestion.replay_connector import ReplayConnector
from trustweather.intelligence.intelligence_engine import DisasterIntelligenceEngine


def test_end_to_end_demo_never_masquerades_as_a_live_verified_alert():
    weather = OpenMeteoConnector().fetch(force_cyclone_scenario=True)
    replay = ReplayConnector().fetch(locality="Moosarambagh", limit=100, include_demo=True)
    intelligence = DisasterIntelligenceEngine().process_raw_reports(
        replay["reports"],
        weather_telemetry=weather,
    )
    fused = MultimodalFusionEngine().synthesize_emergency_feed(
        intelligence_results=intelligence,
        weather_telemetry=weather,
    )

    sample_path = settings.SAMPLES_DIR / "viral_evacuation_video.json"
    with sample_path.open("r", encoding="utf-8") as sample_file:
        message = json.load(sample_file)
    firewall = EmergencyMessageFirewall().process_message(message)

    assert weather["is_simulated"] is True
    assert replay["is_simulated"] is True
    assert intelligence["incidents"]
    assert intelligence["incidents"][0]["status"] == "simulated"
    assert fused["physical_incidents"][0]["verification_status"] == "simulation"
    assert fused["physical_incidents"][0]["confidence_pct"] is None
    assert firewall["is_released"] is False
    assert firewall["rumor_card"]["verification_status"] == "Unverified"
    assert firewall["rumor_card"]["source_url"] is None
