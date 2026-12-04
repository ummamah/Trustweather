"""End-to-End benchmark scenario test: Cyclone Hyderabad.
This test validates the full platform pipeline from raw inputs to final incident report.
"""
import json
import pytest
from trustweather.config import settings
from trustweather.ingestion.open_meteo import OpenMeteoConnector
from trustweather.ingestion.replay_connector import ReplayConnector
from trustweather.intelligence.intelligence_engine import DisasterIntelligenceEngine
from trustweather.fusion.fusion_engine import MultimodalFusionEngine
from trustweather.fusion.firewall import EmergencyMessageFirewall
from trustweather.trust.trust_engine import EmergencyTrustEngine

def test_end_to_end_cyclone_hyderabad():
    """
    Full Cyclone Hyderabad benchmark scenario:

    INPUTS:
    1. Open-Meteo signal: 115 mm/hr rainfall, 65 km/h gusts, pressure 988 hPa
    2. 37 citizen reports within 4 km of Musi River / Moosarambagh
    3. 8 flood videos/images
    4. Viral forwarded video: "Official" evacuation order (DEEPFAKE - no Ed25519 sig)

    EXPECTED OUTPUTS:
    - Physical flooding incident: ThreatLevel = Critical, confidence >= 94%
    - Viral evacuation video: Authenticity score < 30%, QUARANTINED by Firewall
    - Rumor->Reality card generated debunking the evacuation claim
    """
    print("\n" + "="*70)
    print("RUNNING: Cyclone Hyderabad End-to-End Scenario")
    print("="*70)

    # --- STEP 1: Weather Signal ---
    weather_connector = OpenMeteoConnector()
    weather = weather_connector.fetch(force_cyclone_scenario=True)

    precip = weather["current"]["precipitation_mm"]
    wind = weather["current"]["wind_speed_kmh"]
    assert precip >= 100.0, f"Expected heavy rainfall >= 100 mm, got {precip}"
    assert wind >= 60.0, f"Expected gale winds >= 60 km/h, got {wind}"
    print(f"[OK] Weather Signal: {precip:.1f} mm/hr rainfall, {wind:.1f} km/h gusts")

    # --- STEP 2: Citizen Reports (37 clustered near Moosarambagh) ---
    replay = ReplayConnector()
    feed = replay.fetch(locality="Moosarambagh", limit=100)
    citizen_reports = feed["reports"]
    assert feed["matched_count"] >= 37, f"Expected >= 37 reports, got {feed['matched_count']}"
    print(f"[OK] Citizen Reports: {feed['matched_count']} reports loaded from Moosarambagh / Musi River area")

    # --- STEP 3: Disaster Intelligence Engine (cluster + confidence) ---
    intel_engine = DisasterIntelligenceEngine()
    intel_results = intel_engine.process_raw_reports(citizen_reports, weather_telemetry=weather)

    assert intel_results["clusters_formed"] >= 1
    primary_incident = intel_results["incidents"][0]

    print(f"[OK] Clustering: {intel_results['clusters_formed']} cluster(s) formed")
    print(f"     Primary Incident: {primary_incident['event_type'].upper()} | "
          f"Reports: {primary_incident['report_count']} | "
          f"Media Evidence: {primary_incident['media_evidence_count']} videos/frames")

    assert primary_incident["event_type"] == "flood"
    assert primary_incident["report_count"] >= 30
    assert primary_incident["media_evidence_count"] >= 5
    print(f"[OK] Visual Evidence: {primary_incident['media_evidence_count']} flood frames confirmed")

    # --- STEP 4: Fusion Engine (confidence score calculation) ---
    fusion_engine = MultimodalFusionEngine()
    full_feed = fusion_engine.synthesize_emergency_feed(
        intelligence_results=intel_results,
        weather_telemetry=weather,
    )

    assert full_feed["total_physical_incidents"] >= 1
    fused_incident = full_feed["physical_incidents"][0]

    confidence = fused_incident["confidence_pct"]
    threat_level = fused_incident["threat_level"]

    print(f"\n[OK] FUSION RESULT:")
    print(f"     Threat Level: {threat_level}")
    print(f"     Confidence:   {confidence:.1f}%")
    print(f"     Locality:     {fused_incident['locality']}")

    assert threat_level == "Critical", f"Expected Critical threat level, got {threat_level}"
    assert confidence >= 94.0, f"Expected >= 94% confidence, got {confidence:.1f}%"

    # --- STEP 5: Viral Evacuation Video (Trust Engine + Firewall) ---
    fake_file = settings.SAMPLES_DIR / "viral_evacuation_video.json"
    with open(fake_file, "r", encoding="utf-8") as f:
        fake_payload = json.load(f)

    trust_engine = EmergencyTrustEngine()
    trust_report = trust_engine.evaluate_message(fake_payload)

    auth_score = trust_report["authenticity_score"]
    classification = trust_report["classification"]

    print(f"\n[OK] TRUST ENGINE - Viral Evacuation Video:")
    print(f"     Authenticity Score: {auth_score:.1f}/100")
    print(f"     Classification:    {classification}")
    print(f"     Video Manip Prob:  {trust_report['detailed_checks']['video']['manipulation_probability']:.1%}")
    print(f"     Audio Synth Prob:  {trust_report['detailed_checks']['audio']['synthetic_probability']:.1%}")
    print(f"     Context Check:     {trust_report['detailed_checks']['context']['explanation']}")

    assert auth_score < 30.0, f"Expected auth score < 30%, got {auth_score:.1f}"
    assert classification == "FAKE"
    assert trust_report["meets_firewall_threshold"] is False

    # --- STEP 6: Firewall Quarantine + Rumor->Reality Card ---
    firewall = EmergencyMessageFirewall()
    firewall_result = firewall.process_message(fake_payload)

    assert firewall_result["is_released"] is False
    assert firewall_result["firewall_status"] == "QUARANTINED_FOR_REVIEW"
    assert firewall_result["rumor_card"] is not None

    card = firewall_result["rumor_card"]
    assert "No city-wide evacuation" in card["reality_statement"]

    print(f"\n[OK] FIREWALL: Message QUARANTINED")
    print(f"     Firewall Status: {firewall_result['firewall_status']}")
    print(f"[OK] RUMOR->REALITY CARD Generated:")
    print(f"     Verification: {card['verification_status']}")
    print(f"     Reality:      {card['reality_statement'][:120]}...")
    print(f"     Action:       {card['recommended_action']}")

    print("\n" + "="*70)
    print("SCENARIO COMPLETE — ALL ASSERTIONS PASSED")
    print(f"  Flooding Incident: {threat_level} at {confidence:.1f}% confidence [PASS]")
    print(f"  Fake Video: Auth Score {auth_score:.1f}/100, {classification} [PASS]")
    print(f"  Firewall: {firewall_result['firewall_status']} [PASS]")
    print(f"  Rumor Card: Generated [PASS]")
    print("="*70)

