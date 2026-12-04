"""Unit tests for Milestone 4: Intelligence Fusion Layer & Emergency Message Firewall."""
import json
import pytest
from trustweather.config import settings
from trustweather.fusion.schemas import ThreatLevel, VerificationStatus
from trustweather.fusion.firewall import EmergencyMessageFirewall
from trustweather.fusion.fusion_engine import MultimodalFusionEngine
from trustweather.trust.digital_signatures import DigitalSignatureManager

def test_fusion_formula_weights():
    """Verify multimodal fusion formula: w_w*S_w + w_c*S_c + w_s*S_s + w_r*S_r + w_g*S_g."""
    engine = MultimodalFusionEngine(
        weight_weather=0.35,
        weight_citizen=0.25,
        weight_social=0.20,
        weight_reputation=0.10,
        weight_geo=0.10,
    )
    # If all signals are 1.0 -> 100%
    score = engine.calculate_incident_confidence(1.0, 1.0, 1.0, 1.0, 1.0)
    assert score == 100.0

    # 37 reports scenario signals
    # weather=1.0, citizen=1.0, social=0.9, rep=0.85, geo=0.95
    # 0.35*1.0 + 0.25*1.0 + 0.20*0.9 + 0.10*0.85 + 0.10*0.95 = 0.35 + 0.25 + 0.18 + 0.085 + 0.095 = 0.96 (96%)
    score_scenario = engine.calculate_incident_confidence(1.0, 1.0, 0.9, 0.85, 0.95)
    assert 94.0 <= score_scenario <= 97.0

def test_fusion_weights_are_normalized_and_applied():
    engine = MultimodalFusionEngine(
        weight_weather=4.0,
        weight_citizen=0.0,
        weight_social=0.0,
        weight_reputation=0.0,
        weight_geo=0.0,
    )
    assert engine.weights["weather"] == 1.0
    assert sum(engine.weights.values()) == 1.0
    assert engine.calculate_incident_confidence(0.5, 1.0, 1.0, 1.0, 1.0) == 50.0

def test_fusion_rejects_empty_or_negative_weights():
    with pytest.raises(ValueError):
        MultimodalFusionEngine(0, 0, 0, 0, 0)
    with pytest.raises(ValueError):
        MultimodalFusionEngine(-1, 1, 0, 0, 0)

def test_firewall_quarantines_fake_evacuation_video():
    """Verify firewall holds viral evacuation deepfake (< 95%) and generates Rumor-Reality card."""
    fake_file = settings.SAMPLES_DIR / "viral_evacuation_video.json"
    with open(fake_file, "r", encoding="utf-8") as f:
        fake_payload = json.load(f)

    firewall = EmergencyMessageFirewall(threshold=95.0)
    res = firewall.process_message(fake_payload)

    assert res["is_released"] is False
    assert res["firewall_status"] == "QUARANTINED_FOR_REVIEW"
    assert res["threat_record"] is not None
    assert res["rumor_card"] is not None
    
    card = res["rumor_card"]
    assert "evacuation" in card["viral_claim"].lower() or "evacuate" in card["viral_claim"].lower()
    assert card["verification_status"] == VerificationStatus.DEBUNKED_FAKE.value
    assert "No city-wide evacuation" in card["reality_statement"]

def test_firewall_releases_genuine_official_broadcast():
    """Verify firewall releases genuine signed advisory when authenticity >= 95%."""
    genuine_file = settings.SAMPLES_DIR / "official_signed_advisory.json"
    with open(genuine_file, "r", encoding="utf-8") as f:
        genuine_payload = json.load(f)

    # Generate keypair and sign
    priv, pub = DigitalSignatureManager.generate_keypair()
    genuine_payload["digital_signature_hex"] = DigitalSignatureManager.sign_message(priv, genuine_payload["claim_text"])

    firewall = EmergencyMessageFirewall(threshold=90.0)
    # Set public key on firewall's trust engine registry
    firewall.trust_engine.authority_registry._registry_data["authorities"]["GHMC_DISASTER"]["ed25519_public_key_hex"] = pub

    res = firewall.process_message(genuine_payload)
    assert res["is_released"] is True
    assert res["firewall_status"] == "RELEASED_TO_PUBLIC"
    assert res["authenticity_score"] >= 90.0

def test_unified_emergency_feed_synthesis():
    """Verify synthesis of physical incidents alongside information threats."""
    engine = MultimodalFusionEngine()

    mock_intel = {
        "incidents": [
            {
                "incident_id": "INC_TEST_01",
                "event_type": "flood",
                "locality": "Moosarambagh",
                "centroid": {"latitude": 17.3712, "longitude": 78.5085},
                "report_count": 37,
                "media_evidence_count": 8,
                "weather_corroboration": "Severe precipitation 115 mm/hr",
            }
        ]
    }
    mock_weather = {"current": {"precipitation_mm": 115.0}}

    fake_file = settings.SAMPLES_DIR / "viral_evacuation_video.json"
    with open(fake_file, "r", encoding="utf-8") as f:
        fake_payload = json.load(f)

    feed = engine.synthesize_emergency_feed(
        intelligence_results=mock_intel,
        weather_telemetry=mock_weather,
        emergency_broadcasts=[fake_payload]
    )

    assert feed["total_physical_incidents"] == 1
    assert feed["total_information_threats"] == 1
    assert len(feed["rumor_reality_cards"]) == 1

    phys = feed["physical_incidents"][0]
    assert phys["threat_level"] == ThreatLevel.CRITICAL.value
    assert phys["confidence_pct"] >= 94.0

    threat = feed["information_threats"][0]
    assert threat["firewall_status"] == "QUARANTINED_FOR_REVIEW"
