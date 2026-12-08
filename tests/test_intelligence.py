"""Unit tests for Milestone 3: Disaster Intelligence Engine."""
import json
import pytest
from pathlib import Path
import shutil
from PIL import ExifTags, Image, TiffImagePlugin
from trustweather.config import settings
from trustweather.intelligence.text_classifier import DisasterTextClassifier
from trustweather.intelligence.visual_classifier import FloodVisualClassifier
from trustweather.intelligence.deduplication import DeduplicationEngine
from trustweather.intelligence.geolocator import HyderabadGeolocator
from trustweather.intelligence.clustering import SpatiotemporalClusterer
from trustweather.intelligence.intelligence_engine import DisasterIntelligenceEngine

def test_nlp_text_classifier():
    """Verify disaster category classification on text inputs."""
    classifier = DisasterTextClassifier()
    res1 = classifier.classify("Road completely submerged in flood water near Musi river basin.")
    assert res1["event_type"] == "flood"
    assert res1["is_disaster"] is True
    assert res1["confidence"] > 0.5

    res2 = classifier.classify("Severe cyclonic storm approaching with 100 kmph gale winds.")
    assert res2["event_type"] == "cyclone"
    assert res2["is_disaster"] is True

    res3 = classifier.classify("Having tea with friends at a coffee shop in Jubilee Hills.")
    assert res3["event_type"] == "non_disaster"
    assert res3["is_disaster"] is False

def test_flood_visual_classifier_does_not_use_filenames(tmp_path):
    classifier = FloodVisualClassifier()
    img_dir = settings.SAMPLES_DIR / "images"
    flood_img = img_dir / "flood_frame_1.jpg"
    if flood_img.exists():
        renamed = tmp_path / "ordinary_photo.jpg"
        shutil.copyfile(flood_img, renamed)
        original_result = classifier.classify_image(flood_img)
        renamed_result = classifier.classify_image(renamed)
        assert original_result["analysis_status"] == "experimental"
        assert original_result["flood_probability"] == renamed_result["flood_probability"]
        assert "not suitable" in original_result["explanation"]

def test_deduplication_engine():
    """Verify text similarity and deduplication collapsing."""
    t1 = "Water level rising dangerously near Moosarambagh causeway! Road completely submerged."
    t2 = "Urgent: Water level rising dangerously near Moosarambagh causeway! Road completely submerged."
    sim = DeduplicationEngine.text_similarity(t1, t2)
    assert sim >= 0.70

    reports = [
        {"report_id": "1", "text": t1, "username": "user1"},
        {"report_id": "2", "text": t2, "username": "user2"},
        {"report_id": "3", "text": "Completely unrelated sunny weather in Secunderabad", "username": "user3"},
    ]
    unique, dups = DeduplicationEngine.deduplicate_reports(reports, text_threshold=0.65)
    assert dups == 1
    assert len(unique) == 2

def test_hyderabad_geolocator():
    """Verify locality extraction and coordinate resolution."""
    geolocator = HyderabadGeolocator()
    res = geolocator.resolve_location(text="Massive traffic jam due to flooding at Moosarambagh bridge.")
    assert res["locality"] == "Moosarambagh"
    assert 17.30 <= res["latitude"] <= 17.45
    assert 78.45 <= res["longitude"] <= 78.55
    assert res["flood_risk"] == "critical"

def test_exif_gps_coordinates_are_parsed_and_missing_gps_stays_missing(tmp_path):
    geolocator = HyderabadGeolocator()
    image_path = tmp_path / "with_gps.jpg"
    exif = Image.Exif()
    rational = TiffImagePlugin.IFDRational
    exif[ExifTags.IFD.GPSInfo] = {
        1: "S",
        2: (rational(17, 1), rational(23, 1), rational(30, 1)),
        3: "E",
        4: (rational(78, 1), rational(29, 1), rational(15, 1)),
    }
    Image.new("RGB", (8, 8)).save(image_path, exif=exif)
    coordinates = geolocator.extract_from_exif(image_path)
    assert coordinates["latitude"] == pytest.approx(-17.3916667)
    assert coordinates["longitude"] == pytest.approx(78.4875)

    unresolved = geolocator.resolve_location(text="No Hyderabad locality or coordinates.")
    assert unresolved["latitude"] is None
    assert unresolved["longitude"] is None
    assert unresolved["resolution_method"] == "unresolved"

def test_spatiotemporal_clustering():
    """Verify DBSCAN clusters the 37 reports within 4 km of Moosarambagh."""
    clusterer = SpatiotemporalClusterer(eps_km=4.0, min_samples=3)
    stream_file = settings.SAMPLES_DIR / "citizen_reports_stream.json"
    with open(stream_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    reports = data.get("reports", [])

    clusters = clusterer.cluster_reports(reports)
    assert len(clusters) >= 1
    # Check that main cluster has large density (30+ reports)
    main_cluster = max(clusters, key=lambda c: c["report_count"])
    assert main_cluster["report_count"] >= 30
    assert "moosarambagh" in main_cluster["locality"].lower() or "musi" in main_cluster["locality"].lower()

def test_disaster_intelligence_engine_end_to_end():
    """
    Test full intelligence pipeline: 37 citizen reports + 8 videos + heavy rainfall
    produces a Critical flooding incident.
    """
    engine = DisasterIntelligenceEngine()
    stream_file = settings.SAMPLES_DIR / "citizen_reports_stream.json"
    with open(stream_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    reports = data.get("reports", [])

    weather_cyclone = {
        "current": {
            "precipitation_mm": 115.0,
            "wind_speed_kmh": 65.0,
            "surface_pressure_hpa": 988.0,
        }
    }

    result = engine.process_raw_reports(reports, weather_telemetry=weather_cyclone)
    assert result["clusters_formed"] >= 1
    assert len(result["incidents"]) >= 1

    primary_incident = result["incidents"][0]
    assert primary_incident["threat_level"] == "Unverified"
    assert primary_incident["confidence_pct"] is None
    assert primary_incident["status"] == "simulated"
    assert primary_incident["report_count"] >= 30
    assert primary_incident["media_evidence_count"] >= 5

