"""API tests for honest source status, explicit demo mode, and safe trust results."""
import json

from fastapi import HTTPException

from trustweather.api.main import app, health_check, root
from trustweather.api import routes_fusion, routes_intel
from trustweather.api.routes_fusion import (
    check_broadcast,
    get_unified_feed,
    run_cyclone_scenario,
)
from trustweather.api.routes_intel import analyze_reports, get_citizen_reports, get_weather
from trustweather.api.routes_trust import (
    BroadcastPayload,
    evaluate_broadcast,
    generate_keypair,
    lookup_authority,
    sign_message,
    verify_signature,
)
from trustweather.config import settings
from trustweather.fusion.schemas import VerificationStatus


def _sample(name):
    with (settings.SAMPLES_DIR / name).open("r", encoding="utf-8") as sample_file:
        return json.load(sample_file)


def test_app_metadata_and_routes():
    assert app.title == "TrustWeather Public Information API"
    assert app.version == settings.APP_VERSION
    paths = app.openapi()["paths"]
    assert "/reports" in paths
    assert "/fusion/feed" in paths


def test_health_and_root_use_configured_city():
    assert root()["status"] == "available"
    assert settings.TARGET_CITY_NAME in root()["target_city"]
    assert health_check()["status"] == "healthy"


def test_trust_evaluation_never_turns_filename_into_a_verdict():
    payload = BroadcastPayload(**_sample("viral_evacuation_video.json"))
    report = evaluate_broadcast(payload)
    assert report["authenticity_score"] is None
    assert report["classification"] == "UNVERIFIED"
    assert report["meets_firewall_threshold"] is False
    assert report["detailed_checks"]["video"]["analysis_status"] == "not_analyzed"
    assert report["detailed_checks"]["audio"]["analysis_status"] == "not_analyzed"


def test_demo_signing_tools_are_debug_gated(monkeypatch):
    monkeypatch.setattr(settings, "DEBUG", False)
    try:
        generate_keypair()
    except HTTPException as exc:
        assert exc.status_code == 404
    else:
        raise AssertionError("Private signing keys must not be exposed outside DEBUG mode.")

    monkeypatch.setattr(settings, "DEBUG", True)
    keys = generate_keypair()
    signed = sign_message(keys["private_key_hex"], "Test message")
    assert verify_signature(keys["public_key_hex"], "Test message", signed["signature_hex"])["is_valid"]


def test_simulated_authority_registry_is_not_official_verification():
    authority = lookup_authority("GHMC_DISASTER")
    assert authority["is_registered_authority"] is True
    assert authority["is_simulated"] is True
    report = evaluate_broadcast(BroadcastPayload(
        sender_id="GHMC_DISASTER",
        claimed_authority="GHMC_DISASTER",
        claim_text="Official public safety update",
    ))
    assert report["verification_status"] == "unverified"
    assert report["evidence_status"]["authority_registry"] == "simulated"


def test_weather_default_is_live_or_truthfully_unavailable(monkeypatch):
    monkeypatch.setattr(routes_intel.weather_connector, "fetch", lambda **kwargs: {
        "status": "unavailable",
        "availability": "unavailable",
        "is_simulated": False,
        "current": {},
        "hourly_forecast": {"time": []},
    })
    data = get_weather()
    assert data["status"] == "unavailable"
    assert data["current"] == {}
    assert "force_cyclone_scenario" not in data


def test_weather_scenario_is_simulated(monkeypatch):
    monkeypatch.setattr(routes_intel.weather_connector, "fetch", lambda **kwargs: {
        "status": "simulated",
        "is_simulated": True,
        "current": {"precipitation_mm": 115.0},
        "weather_warning": "DEMO ONLY",
    })
    data = get_weather(force_cyclone=True)
    assert data["status"] == "simulated"
    assert data["is_simulated"] is True


def test_replay_and_analysis_are_opt_in():
    normal = get_citizen_reports(locality="Moosarambagh")
    assert normal["status"] == "disabled"
    assert normal["reports"] == []

    demo = get_citizen_reports(locality="Moosarambagh", limit=50, demo=True)
    assert demo["status"] == "simulated"
    assert demo["matched_count"] >= 37

    normal_analysis = analyze_reports()
    assert normal_analysis["intelligence_results"]["total_raw_reports"] == 0
    assert normal_analysis["intelligence_results"]["incidents"] == []

    demo_analysis = analyze_reports(demo=True, limit=100)
    incidents = demo_analysis["intelligence_results"]["incidents"]
    assert incidents
    assert incidents[0]["status"] == "simulated"
    assert incidents[0]["confidence_pct"] is None


def test_feed_filters_normal_items_without_injecting_demo(monkeypatch):
    monkeypatch.setattr(routes_fusion.weather_connector, "fetch", lambda **kwargs: {
        "source": "Open-Meteo",
        "source_url": "https://api.open-meteo.com/v1/forecast",
        "status": "live",
        "availability": "live",
        "is_simulated": False,
        "is_stale": False,
        "retrieved_at": "2026-12-07T08:00:00Z",
        "observed_at": "2026-12-07T07:30:00Z",
        "location": {"name": "Hyderabad"},
        "current": {"temperature_c": 25},
    })
    monkeypatch.setattr(routes_fusion.eonet_connector, "fetch", lambda **kwargs: {
        "source": "NASA EONET",
        "status": "unavailable",
        "events": [],
    })
    monkeypatch.setattr(routes_fusion.reliefweb_connector, "fetch", lambda **kwargs: {
        "source": "ReliefWeb",
        "status": "disabled",
        "reports": [],
    })
    result = get_unified_feed()
    assert result["mode"] == "live_sources"
    assert result["demo_label"] is None
    assert len(result["items"]) == 1
    assert result["items"][0]["verification_status"] == "unverified"
    assert result["source_health"]


def test_firewall_never_creates_keyword_based_debunk():
    result = check_broadcast({
        "broadcast_id": "claim",
        "sender_id": "unknown",
        "claim_text": "The whole city is safe and all dams are normal.",
    })
    assert result["is_released"] is False
    assert result["authenticity_score"] is None
    assert result["rumor_card"]["verification_status"] == VerificationStatus.UNVERIFIED.value
    assert result["rumor_card"]["source_url"] is None


def test_scenario_endpoint_is_explicit_and_labeled(monkeypatch):
    monkeypatch.setattr(routes_fusion.weather_connector, "fetch", lambda **kwargs: {
        "source": "Synthetic demo",
        "source_url": None,
        "status": "simulated",
        "availability": "simulated",
        "is_simulated": True,
        "retrieved_at": "2026-12-07T08:00:00Z",
        "current": {},
    })
    monkeypatch.setattr(routes_fusion.eonet_connector, "fetch", lambda **kwargs: {
        "source": "NASA EONET", "status": "unavailable", "events": [],
    })
    monkeypatch.setattr(routes_fusion.reliefweb_connector, "fetch", lambda **kwargs: {
        "source": "ReliefWeb", "status": "disabled", "reports": [],
    })
    result = run_cyclone_scenario()
    assert result["mode"] == "simulation"
    assert result["demo_label"] == "SIMULATED DEMO DATA — NOT LIVE REPORTS"
    assert all(item.get("is_simulated") for item in result["items"])
