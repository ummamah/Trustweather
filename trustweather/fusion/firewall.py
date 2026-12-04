"""Emergency Message Firewall: Gatekeeper for public dissemination of official alerts."""
import time
from typing import Dict, Any, Optional
from trustweather.config import settings
from trustweather.trust.trust_engine import EmergencyTrustEngine
from trustweather.fusion.schemas import RumorToRealityCard, VerificationStatus, InformationThreatRecord

class EmergencyMessageFirewall:
    """Validates and gates emergency messages before public release."""

    def __init__(self, threshold: float = settings.FIREWALL_THRESHOLD):
        self.threshold = threshold
        self.trust_engine = EmergencyTrustEngine()

    def process_message(self, message_payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Evaluates message through Trust Engine and applies firewall rule.
        Returns:
            Dict containing release decision, authenticity score, and optional RumorToRealityCard.
        """
        trust_report = self.trust_engine.evaluate_message(message_payload)
        auth_score = trust_report["authenticity_score"]
        meets_threshold = (auth_score >= self.threshold) and trust_report["detailed_checks"]["signature"]["is_valid"]

        threat_record: Optional[InformationThreatRecord] = None
        rumor_card: Optional[RumorToRealityCard] = None

        if meets_threshold:
            status = "RELEASED_TO_PUBLIC"
            action_desc = "Message successfully verified by Emergency Firewall. Authorized for public broadcast."
        else:
            status = "QUARANTINED_FOR_REVIEW"
            action_desc = f"Message held by Emergency Firewall (Score: {auth_score:.1f}/100 < {self.threshold}%). Suspicious or unverified content."
            
            # Generate Rumor -> Reality Card
            claim_text = message_payload.get("claim_text", "Unknown viral emergency claim")
            manip_prob = trust_report["detailed_checks"]["video"].get("manipulation_probability", 0.0)
            synth_prob = trust_report["detailed_checks"]["audio"].get("synthetic_probability", 0.0)
            highest_manip = max(manip_prob, synth_prob)

            if "evacuate" in claim_text.lower() or "dam" in claim_text.lower():
                reality = "No city-wide evacuation order has been issued. Reservoirs and Musi River gates are discharging water in a controlled manner under continuous monitoring by GHMC and Irrigation officials. Low-lying causeways have precautionary traffic diversions only."
                confirmation = "OFFICIALLY REFUTED by GHMC & TSDMA."
                rec = "Do NOT panic or forward viral WhatsApp/social messages. Rely exclusively on official GHMC, NDMA, and Police handles."
                verif_status = VerificationStatus.DEBUNKED_FAKE
            else:
                reality = "The claimed situation has not been officially confirmed by emergency response agencies. Field units are actively assessing local conditions."
                confirmation = "UNVERIFIED by Municipal Authorities."
                rec = "Awaiting formal verification from field responders."
                verif_status = VerificationStatus.SUSPICIOUS_UNDER_REVIEW

            rumor_card = RumorToRealityCard(
                card_id=f"RUMOR_DEBUNK_{message_payload.get('broadcast_id', 'CLAIM')}",
                viral_claim=claim_text,
                source_count=1,
                verification_status=verif_status,
                deepfake_probability=round(highest_manip, 2),
                official_confirmation=confirmation,
                reality_statement=reality,
                recommended_action=rec,
                timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            )

            threat_record = InformationThreatRecord(
                threat_id=f"THREAT_{message_payload.get('broadcast_id', 'ALERT')}",
                claimed_authority=message_payload.get("claimed_authority", "Unknown"),
                claim_text=claim_text,
                authenticity_score=auth_score,
                manipulation_probability=round(highest_manip, 2),
                firewall_status=status,
                quarantine_reason=trust_report.get("readable_summary", "Failed verification"),
                rumor_card=rumor_card,
                timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            )

        return {
            "broadcast_id": message_payload.get("broadcast_id"),
            "firewall_status": status,
            "is_released": meets_threshold,
            "authenticity_score": auth_score,
            "threshold_required": self.threshold,
            "action_description": action_desc,
            "trust_report": trust_report,
            "threat_record": threat_record.model_dump() if threat_record else None,
            "rumor_card": rumor_card.model_dump() if rumor_card else None,
        }
