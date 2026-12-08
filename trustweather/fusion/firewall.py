"""Conservative emergency-message review gate."""
import time
from typing import Any, Dict

from trustweather.config import settings
from trustweather.fusion.schemas import (
    InformationThreatRecord,
    RumorToRealityCard,
    VerificationStatus,
)
from trustweather.trust.trust_engine import EmergencyTrustEngine


class EmergencyMessageFirewall:
    """Keeps claims unverified unless current authoritative evidence is available."""

    def __init__(self, threshold: float = settings.FIREWALL_THRESHOLD):
        self.threshold = threshold
        self.trust_engine = EmergencyTrustEngine()

    def process_message(self, message_payload: Dict[str, Any]) -> Dict[str, Any]:
        trust_report = self.trust_engine.evaluate_message(message_payload)
        claim_text = str(message_payload.get("claim_text", ""))
        timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        card = RumorToRealityCard(
            card_id=f"REVIEW_{message_payload.get('broadcast_id', 'CLAIM')}",
            viral_claim=claim_text,
            source_count=1,
            verification_status=VerificationStatus.UNVERIFIED,
            deepfake_probability=None,
            official_confirmation="No current authoritative source has been provided.",
            reality_statement=(
                "This claim has not been verified. This system has no linked current official "
                "alert evidence to confirm or refute it."
            ),
            recommended_action=(
                "Do not treat this message as an official instruction. Check the latest "
                "communication from the relevant government emergency agency."
            ),
            timestamp=timestamp,
            source_url=None,
            source_timestamp=None,
        )
        threat = InformationThreatRecord(
            threat_id=f"REVIEW_{message_payload.get('broadcast_id', 'MESSAGE')}",
            claimed_authority=str(message_payload.get("claimed_authority") or "Unknown"),
            claim_text=claim_text,
            authenticity_score=None,
            manipulation_probability=None,
            firewall_status="QUARANTINED_FOR_REVIEW",
            quarantine_reason=trust_report["readable_summary"],
            rumor_card=card,
            timestamp=timestamp,
        )
        return {
            "broadcast_id": message_payload.get("broadcast_id"),
            "firewall_status": "QUARANTINED_FOR_REVIEW",
            "is_released": False,
            "authenticity_score": None,
            "threshold_required": self.threshold,
            "action_description": "Unverified messages are held for human review; no automatic public release is enabled.",
            "trust_report": trust_report,
            "threat_record": threat.model_dump(),
            "rumor_card": card.model_dump(),
        }
