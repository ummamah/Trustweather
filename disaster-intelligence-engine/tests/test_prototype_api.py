import io
import sys
import wave
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.api import national, trust  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402


def test_state_catalog_covers_all_states_and_union_territories():
    response = TestClient(app).get("/api/national/states")

    assert response.status_code == 200
    data = response.json()
    assert data["count"] == 36
    assert sum(item["administrative_type"] == "state" for item in data["states"]) == 28
    assert sum(item["administrative_type"] == "union_territory" for item in data["states"]) == 8


def test_database_readiness_degrades_cleanly_when_no_database_session_exists():
    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = lambda: None
    try:
        response = TestClient(app).get("/api/health")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)

    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
    assert "driver is unavailable" in response.json()["error"]


def test_dashboard_keeps_replay_data_separate_from_live_sources(monkeypatch):
    async def weather():
        return {
            "status": "available",
            "observations": [
                {
                    "state": state[0],
                    "temperature_c": 25,
                    "precipitation_mm": 0,
                    "wind_speed_kmh": 4,
                    "weather_code": 0,
                    "weather_label": "Clear",
                    "is_replay": False,
                    "is_mock": False,
                }
                for state in national.STATE_LOCATIONS
            ],
        }

    async def alerts():
        return {
            "status": "available",
            "alerts": [
                {
                    "title": "Test alert",
                    "state": "Telangana",
                    "verification_status": "source_attributed",
                    "is_replay": False,
                    "is_mock": False,
                }
            ],
        }

    async def gdacs():
        return {
            "status": "available",
            "events": [
                {
                    "event_id": "1",
                    "title": "Test reference",
                    "is_replay": False,
                    "is_mock": False,
                }
            ],
        }

    monkeypatch.setattr(national, "fetch_national_weather", weather)
    monkeypatch.setattr(national, "fetch_imd_alerts", alerts)
    monkeypatch.setattr(national, "fetch_gdacs_events", gdacs)
    response = TestClient(app).get("/api/national/dashboard?demo=true")

    assert response.status_code == 200
    data = response.json()
    assert data["coverage"]["states_and_union_territories"] == 36
    assert data["coverage"]["weather_points_available"] == 36
    assert data["coverage"]["gdacs_event_references"] == 1
    assert data["states"][0]["weather"]["is_replay"] is False
    assert data["incidents"][0]["is_replay"] is True
    assert data["incidents"][0]["is_mock"] is True
    assert data["incidents"][0]["report_count"] == 42
    assert data["incidents"][0]["confidence"] is None


def test_imd_feed_state_mapping_does_not_guess_when_multiple_states_match():
    assert national._state_from_text("Heavy rain warning for Tamil Nadu") == "Tamil Nadu"
    assert national._state_from_text("Tamil Nadu and Kerala weather warning") is None


def test_text_triage_requires_review_and_does_not_persist_reports(monkeypatch):
    class FakeClassifier:
        def classify(self, text):
            return {
                "event_type": "flood",
                "is_disaster": True,
                "confidence": 0.88,
                "class_probabilities": {"flood": 0.71, "other": 0.29},
            }

    monkeypatch.setattr(national, "get_text_classifier", lambda: FakeClassifier())
    response = TestClient(app).post(
        "/api/national/triage",
        json={"text": "Flood reported in Telangana"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["classification"] == "flood"
    assert result["state"] == "Telangana"
    assert result["location_status"] == "matched_from_text"
    assert result["persisted"] is False
    assert "not calibrated" in result["warning"]


def test_text_triage_rejects_unknown_explicit_state(monkeypatch):
    response = TestClient(app).post(
        "/api/national/triage",
        json={"text": "Flooding", "state": "Atlantis"},
    )

    assert response.status_code == 422


def test_gdacs_parser_keeps_india_event_provenance_and_ignores_other_countries():
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "geometry": {"type": "Point", "coordinates": [78.4, 17.3]},
                "properties": {
                    "eventid": 123,
                    "eventtype": "FL",
                    "name": "Flood in India",
                    "country": "India",
                    "alertlevel": "Orange",
                    "iscurrent": "true",
                    "url": {"report": "https://example.test/event"},
                },
            },
            {
                "geometry": {"type": "Point", "coordinates": [0, 0]},
                "properties": {"country": "Japan"},
            },
        ],
    }

    events = national._normalise_gdacs_response(payload)

    assert len(events) == 1
    assert events[0]["event_id"] == "123"
    assert events[0]["is_current"] is True
    assert events[0]["source"] == "GDACS"
    assert events[0]["is_replay"] is False


def test_media_endpoint_returns_experimental_signal_and_does_not_store_upload(monkeypatch):
    class FakeVideoDetector:
        def evaluate_image(self, image):
            assert image.size == (8, 8)
            return {
                "analysis_status": "experimental",
                "manipulation_probability": 0.63,
                "model_trained": True,
            }

    monkeypatch.setattr(trust, "get_video_detector", lambda: FakeVideoDetector())
    image_bytes = io.BytesIO()
    Image.new("RGB", (8, 8), color="blue").save(image_bytes, format="PNG")

    response = TestClient(app).post(
        "/api/trust/analyze",
        files={"media": ("sample.png", image_bytes.getvalue(), "image/png")},
        data={"claim_text": "Sample claim"},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["media_type"] == "image"
    assert result["model_signal"]["analysis_status"] == "experimental"
    assert result["review_status"] == "human_review_required"
    assert result["file_stored"] is False
    assert "not validated" in result["warning"]


def test_audio_upload_uses_bundled_audio_model_interface(monkeypatch):
    class FakeAudioDetector:
        def evaluate_audio(self, audio_path):
            assert audio_path.is_file()
            return {
                "analysis_status": "experimental",
                "synthetic_probability": 0.61,
            }

    monkeypatch.setattr(trust, "get_audio_detector", lambda: FakeAudioDetector())
    audio_bytes = io.BytesIO()
    with wave.open(audio_bytes, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 160)

    response = TestClient(app).post(
        "/api/trust/analyze",
        files={"media": ("sample.wav", audio_bytes.getvalue(), "audio/wav")},
    )

    assert response.status_code == 200
    assert response.json()["media_type"] == "audio"
    assert response.json()["model_signal"]["analysis_status"] == "experimental"


def test_audio_upload_rejects_non_16_bit_pcm_wav():
    audio_bytes = io.BytesIO()
    with wave.open(audio_bytes, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(1)
        audio.setframerate(16000)
        audio.writeframes(b"\x00" * 160)

    response = TestClient(app).post(
        "/api/trust/analyze",
        files={"media": ("sample.wav", audio_bytes.getvalue(), "audio/wav")},
    )

    assert response.status_code == 415
    assert "16-bit PCM" in response.json()["detail"]


def test_media_endpoint_rejects_unknown_file_types():
    response = TestClient(app).post(
        "/api/trust/analyze",
        files={"media": ("payload.exe", b"not media", "application/octet-stream")},
    )

    assert response.status_code == 415
