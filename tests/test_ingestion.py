"""Tests for source normalization, provenance, cache behavior, and demo isolation."""
import json

from trustweather.config import settings
from trustweather.ingestion.gdelt_reliefweb import ReliefWebConnector
from trustweather.ingestion.imd_alerts import IMDAlertsConnector
from trustweather.ingestion.nasa_eonet import NASAEonetConnector
from trustweather.ingestion.open_meteo import OpenMeteoConnector
from trustweather.ingestion.openweather import OpenWeatherConnector
from trustweather.ingestion.replay_connector import ReplayConnector


def test_gazetteer_loading():
    assert settings.GAZETTEER_PATH.exists()
    data = json.loads(settings.GAZETTEER_PATH.read_text(encoding="utf-8"))
    assert data["city"] == "Hyderabad"
    assert "moosarambagh" in data["localities"]
    assert "begumpet" in data["localities"]


def test_open_meteo_normalizes_live_observation_without_default_guesses(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)
    connector = OpenMeteoConnector()
    raw = {
        "current": {
            "time": "2026-12-07T08:30",
            "precipitation": 1.4,
            "temperature_2m": None,
            "relative_humidity_2m": 75,
            "wind_speed_10m": "12.5",
            "wind_gusts_10m": 16,
            "surface_pressure": 1008,
        },
        "hourly": {
            "time": ["2026-12-07T08:00"],
            "precipitation": [1.0],
            "wind_speed_10m": [10],
            "temperature_2m": [25],
        },
    }
    monkeypatch.setattr(connector, "execute_http_get", lambda *args, **kwargs: raw)

    data = connector.fetch()

    assert data["status"] == "live"
    assert data["source_url"] == connector.BASE_URL
    assert data["observed_at"] == "2026-12-07T08:30"
    assert data["retrieved_at"]
    assert data["location"]["name"] == settings.TARGET_CITY_NAME
    assert data["current"]["temperature_c"] is None
    assert data["current"]["wind_speed_kmh"] == 12.5
    assert data["is_simulated"] is False


def test_open_meteo_demo_is_explicitly_simulated(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)
    data = OpenMeteoConnector().fetch(force_cyclone_scenario=True)
    assert data["status"] == "simulated"
    assert data["is_simulated"] is True
    assert "DEMO ONLY" in data["weather_warning"]
    assert data["source_url"] is None
    assert data["observed_at"] is None


def test_failed_weather_source_uses_stale_cache_with_stale_status(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)
    connector = OpenMeteoConnector(cache_ttl=1)
    normalized = connector._normalize_live(
        {"current": {"time": "2026-12-07T08:30", "precipitation": 1.0}},
        settings.TARGET_LATITUDE,
        settings.TARGET_LONGITUDE,
    )
    connector.save_to_cache("open_meteo_17.385_78.4867", normalized)
    cache_path = connector._get_cache_path("open_meteo_17.385_78.4867")
    cache = json.loads(cache_path.read_text(encoding="utf-8"))
    cache["_cached_at"] -= 10
    cache_path.write_text(json.dumps(cache), encoding="utf-8")
    monkeypatch.setattr(connector, "execute_http_get", lambda *args, **kwargs: None)

    data = connector.fetch()

    assert data["status"] == "stale"
    assert data["is_stale"] is True
    assert data["availability"] == "stale"
    assert data["last_error"] is None or isinstance(data["last_error"], str)


def test_unavailable_weather_has_no_success_shaped_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)
    connector = OpenMeteoConnector()
    monkeypatch.setattr(connector, "execute_http_get", lambda *args, **kwargs: None)
    data = connector.fetch()
    assert data["status"] == "unavailable"
    assert data["is_simulated"] is False
    assert data["current"] == {}
    assert data["hourly_forecast"]["time"] == []


def test_nasa_eonet_normalization_deduplicates_and_preserves_coordinates(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)
    connector = NASAEonetConnector()
    events = [
        {
            "id": "event-1",
            "title": "Regional storm",
            "categories": [{"title": "Severe Storms"}],
            "geometry": [{"date": "2026-12-07T08:00:00Z", "coordinates": [78.4, 17.4]}],
            "sources": [{"url": "https://example.gov/event"}],
        },
        {"id": "event-1", "title": "Duplicate"},
    ]
    monkeypatch.setattr(connector, "execute_http_get", lambda *args, **kwargs: {"events": events})
    result = connector.fetch(limit=5)

    assert result["total_events"] == 1
    item = result["events"][0]
    assert item["location"] == {"latitude": 17.4, "longitude": 78.4}
    assert item["observed_at"] == "2026-12-07T08:00:00Z"
    assert item["source_url"] == "https://example.gov/event"
    assert item["verification_status"] == "unverified"
    nearby = connector.filter_nearby(result["events"])
    assert nearby[0]["location"]["target_region"] == settings.TARGET_CITY_NAME
    assert nearby[0]["distance_from_target_km"] < 250
    assert connector.filter_nearby(
        [{**item, "location": {"latitude": 0.0, "longitude": 0.0}}]
    ) == []


def test_reliefweb_normalization_requires_appname_and_deduplicates(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(settings, "RELIEFWEB_APPNAME", None)
    connector = ReliefWebConnector()
    unavailable = connector.fetch()
    assert unavailable["status"] == "disabled"
    assert unavailable["reports"] == []

    reports = [
        {
            "id": "r1",
            "fields": {
                "title": "Flood preparedness report",
                "url": "https://reliefweb.int/report/test",
                "date": {"original": "2026-12-07T08:00:00Z"},
                "source": [{"name": "Original publisher"}],
                "country": [{"name": "India"}],
            },
        },
        {"id": "r1", "fields": {"title": "duplicate"}},
    ]
    monkeypatch.setattr(settings, "RELIEFWEB_APPNAME", "approved-app")
    monkeypatch.setattr(connector, "execute_http_get", lambda *args, **kwargs: {"data": reports})
    result = connector.fetch(limit=5)

    assert result["status"] == "live"
    assert result["count"] == 1
    item = result["reports"][0]
    assert item["published_at"] == "2026-12-07T08:00:00Z"
    assert item["original_publishers"] == ["Original publisher"]
    assert item["verification_status"] == "unverified"


def test_openweather_is_optional_and_reports_disabled(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)
    result = OpenWeatherConnector(api_key=None).fetch()
    assert result["status"] == "disabled"
    assert result["source_url"]


def test_imd_alerts_require_configured_credentials_and_normalize_citations(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(settings, "IMD_ALERTS_URL", None)
    disabled = IMDAlertsConnector().fetch()
    assert disabled["status"] == "disabled"
    assert disabled["alerts"] == []

    monkeypatch.setattr(settings, "IMD_ALERTS_URL", "https://api.imd.gov.in/api/v1/warnings")
    monkeypatch.setattr(settings, "IMD_API_KEY", "test-key")
    monkeypatch.setattr(settings, "IMD_API_BEARER_TOKEN", "test-token")
    connector = IMDAlertsConnector()
    monkeypatch.setattr(connector, "execute_http_get", lambda *args, **kwargs: {
        "data": [{
            "id": "alert-1",
            "title": "Heavy rainfall warning",
            "district": "Hyderabad",
            "issued_at": "2026-12-07T08:00:00Z",
        }],
    })
    result = connector.fetch()
    assert result["status"] == "live"
    alert = result["alerts"][0]
    assert alert["source"] == "India Meteorological Department (IMD)"
    assert alert["published_at"] == "2026-12-07T08:00:00Z"
    assert alert["verification_status"] == "official_source"


def test_replay_is_disabled_by_default_and_explicitly_labeled_demo():
    connector = ReplayConnector()
    disabled = connector.fetch(locality="Moosarambagh")
    assert disabled["status"] == "disabled"
    assert disabled["reports"] == []

    demo = connector.fetch(locality="Moosarambagh", limit=50, include_demo=True)
    assert demo["status"] == "simulated"
    assert demo["is_simulated"] is True
    assert demo["matched_count"] >= 37
    assert all(report["status"] == "simulated" for report in demo["reports"])
    assert all(report["verification_status"] == "simulation" for report in demo["reports"])
