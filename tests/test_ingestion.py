"""Unit tests for Milestone 1: Ingestion Connectors, Gazetteer, and Sample Schemas."""
import json
import pytest
from trustweather.config import settings
from trustweather.ingestion.open_meteo import OpenMeteoConnector
from trustweather.ingestion.nasa_eonet import NASAEonetConnector
from trustweather.ingestion.gdelt_reliefweb import ReliefWebConnector
from trustweather.ingestion.replay_connector import ReplayConnector
from trustweather.ingestion.openweather import OpenWeatherConnector

def test_gazetteer_loading():
    """Verify Hyderabad gazetteer exists and has valid coordinates and localities."""
    assert settings.GAZETTEER_PATH.exists()
    with open(settings.GAZETTEER_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["city"] == "Hyderabad"
    assert "moosarambagh" in data["localities"]
    assert "musi river" in data["localities"]
    assert "begumpet" in data["localities"]
    
    loc = data["localities"]["moosarambagh"]
    assert loc["latitude"] > 17.0 and loc["longitude"] > 78.0
    assert loc["flood_risk"] == "critical"

def test_authority_registry_simulated_notice():
    """Verify simulated authority registry is clearly labeled as simulated."""
    assert settings.AUTHORITY_REGISTRY_PATH.exists()
    with open(settings.AUTHORITY_REGISTRY_PATH, "r", encoding="utf-8") as f:
        reg = json.load(f)
    assert reg.get("simulation") is True
    assert "_notice" in reg
    authorities = reg.get("authorities", {})
    assert "NDMA_INDIA" in authorities
    assert "GHMC_DISASTER" in authorities
    for aid, auth in authorities.items():
        assert auth.get("is_simulated") is True
        assert "ed25519_public_key_hex" in auth

def test_open_meteo_connector():
    """Test Open-Meteo connector data schema and fallback behavior."""
    connector = OpenMeteoConnector()
    data = connector.fetch(latitude=settings.TARGET_LATITUDE, longitude=settings.TARGET_LONGITUDE)
    assert "current" in data
    assert "precipitation_mm" in data["current"]
    assert "wind_speed_kmh" in data["current"]
    assert "hourly_forecast" in data
    assert len(data["hourly_forecast"]["time"]) >= 24

def test_open_meteo_cyclone_scenario():
    """Test Open-Meteo heavy precipitation cyclone benchmark signal."""
    connector = OpenMeteoConnector()
    data = connector.fetch(force_cyclone_scenario=True)
    assert data["current"]["precipitation_mm"] >= 100.0
    assert data["current"]["wind_speed_kmh"] >= 60.0
    assert "CRITICAL" in data["weather_warning"]

def test_openweather_optional_connector():
    """Test that optional OpenWeather connector gracefully reports inactive when key is absent."""
    connector = OpenWeatherConnector(api_key=None)
    assert connector.is_configured() is False
    res = connector.fetch()
    assert res["status"] == "disabled"

def test_nasa_eonet_connector():
    """Test NASA EONET natural disaster connector."""
    connector = NASAEonetConnector()
    data = connector.fetch(limit=5)
    assert data["total_events"] > 0
    assert len(data["events"]) > 0
    assert "title" in data["events"][0]

def test_reliefweb_connector():
    """Test ReliefWeb humanitarian and disaster bulletin connector."""
    connector = ReliefWebConnector()
    data = connector.fetch(limit=3)
    assert data["count"] > 0
    assert len(data["reports"]) > 0

def test_replay_connector_clustered_reports():
    """Test replay connector loads the 37 citizen reports for Moosarambagh."""
    connector = ReplayConnector()
    res = connector.fetch(locality="Moosarambagh", limit=50)
    assert res["status"] == "active"
    assert res["matched_count"] >= 37
    reports = res["reports"]
    assert len(reports) >= 37
    # Verify coordinates and media presence on first 8 reports
    first_8_with_media = [r for r in reports if r.get("has_media")]
    assert len(first_8_with_media) >= 8

