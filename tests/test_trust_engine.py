"""Unit tests for Milestone 2: Emergency Trust Engine."""
import json
import pytest
from PIL import Image
from trustweather.config import settings
from trustweather.trust.digital_signatures import DigitalSignatureManager
from trustweather.trust.authority_registry import AuthorityRegistry
from trustweather.trust.metadata_analyzer import MetadataAnalyzer
from trustweather.trust.context_checker import ContextConsistencyChecker
from trustweather.trust.video_detector import VideoDeepfakeDetector
from trustweather.trust.audio_detector import AudioAuthenticityDetector
from trustweather.trust.trust_engine import EmergencyTrustEngine

def test_digital_signature_roundtrip():
    """Verify Ed25519 key generation, signing, and verification."""
    priv, pub = DigitalSignatureManager.generate_keypair()
    msg = "Official Weather Alert: Rainfall of 100mm expected in Hyderabad."
    sig = DigitalSignatureManager.sign_message(priv, msg)
    assert DigitalSignatureManager.verify_signature(pub, msg, sig) is True
    # Tampered message
    assert DigitalSignatureManager.verify_signature(pub, msg + " TAMPERED", sig) is False
    # Corrupt signature
    assert DigitalSignatureManager.verify_signature(pub, msg, "00" * 64) is False

def test_authority_registry_lookup():
    """Verify official authorities are recognized and unverified users receive low score."""
    registry = AuthorityRegistry()
    res = registry.evaluate_source(sender_id="@GHMCOnline")
    assert res["is_registered_authority"] is True
    assert res["score"] >= 0.85
    assert res["is_simulated"] is True

    fake_res = registry.evaluate_source(sender_id="anonymous_bot_99")
    assert fake_res["is_registered_authority"] is False
    assert fake_res["score"] < 0.30

def test_metadata_analyzer_manipulation_flags():
    """Verify detection of Premiere/DeepFaceLab manipulation markers."""
    meta = {
        "software": "Adobe Premiere Pro 2024 / DeepFaceLab",
        "created_timestamp_mismatch": True,
        "gps_coordinates_present": False,
        "device_model": "Unknown Virtual Device"
    }
    res = MetadataAnalyzer.analyze_image_or_payload(metadata_dict=meta)
    assert res["score"] < 0.40
    assert len(res["flags"]) >= 2

def test_context_consistency_contradiction():
    """Verify contradiction detection against official dam and evacuation bulletins."""
    fake_claim = "Emergency: all dams have collapsed in Hyderabad! Evacuate the entire city immediately!"
    res = ContextConsistencyChecker.evaluate(claim_text=fake_claim)
    assert res["is_consistent"] is False
    assert res["contradiction_count"] >= 1
    assert res["score"] <= 0.20

    genuine_claim = "GHMC DRF teams clearing waterlogging at Moosarambagh causeway. Follow official route diversions."
    res_gen = ContextConsistencyChecker.evaluate(claim_text=genuine_claim)
    assert res_gen["is_consistent"] is True
    assert res_gen["score"] >= 0.90

def test_uploaded_image_analysis_reports_backend_and_bounded_score():
    detector = VideoDeepfakeDetector()
    result = detector.evaluate_image(Image.new("RGBA", (32, 32), color=(100, 100, 100, 255)))
    assert 0.0 <= result["manipulation_probability"] <= 1.0
    assert result["detector_backend"] in {"trained_cnn_checkpoint", "artifact_heuristic"}
    assert isinstance(result["model_trained"], bool)
    assert "model_load_error" in result
    assert "not validated" in result["explanation"]

def test_viral_evacuation_video_quarantined():
    """
    Test End-to-End Trust Engine evaluation on the benchmark viral evacuation deepfake:
    Must output authenticity score < 30%, classified as FAKE, and held by Firewall.
    """
    fake_file = settings.SAMPLES_DIR / "viral_evacuation_video.json"
    with open(fake_file, "r", encoding="utf-8") as f:
        payload = json.load(f)

    engine = EmergencyTrustEngine()
    report = engine.evaluate_message(payload)

    assert report["authenticity_score"] < 30.0, f"Expected < 30%, got {report['authenticity_score']}"
    assert report["classification"] == "FAKE"
    assert report["meets_firewall_threshold"] is False
    assert report["firewall_status"] == "QUARANTINED_FOR_REVIEW"
    assert "detailed_checks" in report

def test_genuine_official_bulletin_trusted():
    """
    Test End-to-End Trust Engine on genuine official bulletin:
    Must output authenticity score >= 85%, classified as TRUSTED.
    """
    genuine_file = settings.SAMPLES_DIR / "official_signed_advisory.json"
    with open(genuine_file, "r", encoding="utf-8") as f:
        payload = json.load(f)

    # Re-sign with matching GHMC private key for test verification
    priv, pub = DigitalSignatureManager.generate_keypair()
    payload["digital_signature_hex"] = DigitalSignatureManager.sign_message(priv, payload["claim_text"])
    
    # Temporarily set registry public key to match
    engine = EmergencyTrustEngine()
    engine.authority_registry._registry_data["authorities"]["GHMC_DISASTER"]["ed25519_public_key_hex"] = pub

    report = engine.evaluate_message(payload)
    assert report["authenticity_score"] >= 85.0
    assert report["classification"] == "TRUSTED"
    assert report["detailed_checks"]["signature"]["is_valid"] is True

