"""API integration tests for all API route handlers and endpoints.
Directly tests endpoint logic and payload handling without triggering
external event-loop thread blocking in the Windows sandbox.
"""
import json
import pytest
from trustweather.api.main import app, root, health_check
from trustweather.api.routes_trust import (
    evaluate_broadcast,
    generate_keypair,
    sign_message,
    verify_signature,
    lookup_authority,
    BroadcastPayload,
)
from trustweather.api.routes_intel import (
    get_weather,
    get_citizen_reports,
    analyze_reports,
)
from trustweather.api.routes_fusion import (
    check_broadcast,
    get_unified_feed,
    run_cyclone_scenario,
)
from trustweather.config import settings


def test_app_metadata_and_routes():
    """FastAPI app instance should have title, routes, and metadata configured."""
    assert app.title == "TrustWeather AI API"
    assert app.version == "1.0.0"

    route_paths = [getattr(r, "path", "") for r in app.routes]
    assert "/" in route_paths
    assert "/health" in route_paths


def test_health_and_root_endpoints():
    """API root and health check should return expected status and metadata."""
    r_root = root()
    assert r_root["platform"] == "TrustWeather AI"
    assert "Hyderabad" in r_root["target_city"]
    assert "/trust" in str(r_root["modules"])

    r_health = health_check()
    assert r_health["status"] == "healthy"


def test_trust_evaluate_fake_broadcast():
    """Trust evaluation route should classify viral evacuation fake message as FAKE."""
    fake_file = settings.SAMPLES_DIR / "viral_evacuation_video.json"
    with open(fake_file, "r", encoding="utf-8") as f:
        payload_dict = json.load(f)

    payload = BroadcastPayload(**payload_dict)
    data = evaluate_broadcast(payload)

    assert data["authenticity_score"] < 50.0
    assert data["classification"] == "FAKE"
    assert data["meets_firewall_threshold"] is False


def test_trust_keypair_generation_and_verification():
    """Keypair and signature endpoints should generate and verify valid Ed25519 signatures."""
    keys = generate_keypair()
    priv = keys["private_key_hex"]
    pub = keys["public_key_hex"]
    assert len(priv) == 64
    assert len(pub) == 64

    msg = "Official Flood Evacuation Warning for Sector 4"
    signed = sign_message(priv, msg)
    assert len(signed["signature_hex"]) == 128

    verification = verify_signature(pub, msg, signed["signature_hex"])
    assert verification["is_valid"] is True


def test_trust_authority_lookup():
    """Authority lookup endpoint should verify simulated registry authorities."""
    auth_data = lookup_authority("GHMC_DISASTER")
    assert auth_data["is_registered_authority"] is True
    assert auth_data["score"] >= 0.85


def test_intelligence_weather_cyclone():
    """Weather endpoint should return cyclone scenario with critical rainfall."""
    data = get_weather(force_cyclone=True)
    assert data["current"]["precipitation_mm"] >= 100.0
    assert "CRITICAL" in data["weather_warning"]


def test_intelligence_citizen_reports():
    """Citizen reports endpoint should return reports from replay stream."""
    data = get_citizen_reports(locality="Moosarambagh", limit=50)
    assert data["matched_count"] >= 37


def test_intelligence_analyze_pipeline():
    """Full intelligence analysis pipeline should return Critical flooding incident."""
    data = analyze_reports(force_cyclone=True, limit=100)
    incidents = data["intelligence_results"].get("incidents", [])
    assert len(incidents) >= 1
    primary = incidents[0]
    assert primary["threat_level"] == "Critical"
    assert primary["confidence_pct"] >= 90.0


def test_firewall_check_fake_broadcast():
    """Firewall endpoint should quarantine the viral evacuation fake video."""
    fake_file = settings.SAMPLES_DIR / "viral_evacuation_video.json"
    with open(fake_file, "r", encoding="utf-8") as f:
        payload = json.load(f)

    data = check_broadcast(payload)
    assert data["is_released"] is False
    assert data["firewall_status"] == "QUARANTINED_FOR_REVIEW"
    assert data["rumor_card"] is not None


def test_cyclone_hyderabad_scenario_endpoint():
    """
    Full Cyclone Hyderabad benchmark scenario endpoint:
    - Flooding incident should be Critical, >= 94% confidence
    - Viral fake broadcast should be quarantined
    - Rumor->Reality card should be generated
    """
    data = run_cyclone_scenario()

    # Physical incidents
    assert data["total_physical_incidents"] >= 1
    primary = data["physical_incidents"][0]
    assert primary["threat_level"] == "Critical"
    assert primary["confidence_pct"] >= 94.0

    # Information threats
    assert data["total_information_threats"] >= 1
    threat = data["information_threats"][0]
    assert threat["firewall_status"] == "QUARANTINED_FOR_REVIEW"

    # Rumor->Reality card generated
    assert len(data["rumor_reality_cards"]) >= 1
    card = data["rumor_reality_cards"][0]
    assert "No city-wide evacuation" in card["reality_statement"]
