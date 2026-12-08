"""Evidence inventory for emergency messages; no unsupported authenticity score."""
import time
from pathlib import Path
from typing import Any, Dict

from trustweather.trust.authority_registry import AuthorityRegistry
from trustweather.trust.audio_detector import AudioAuthenticityDetector
from trustweather.trust.digital_signatures import DigitalSignatureManager
from trustweather.trust.metadata_analyzer import MetadataAnalyzer
from trustweather.trust.video_detector import VideoDeepfakeDetector
from trustweather.trust.context_checker import ContextConsistencyChecker


class EmergencyTrustEngine:
    """Reports evidence states without converting missing evidence into trust."""

    def __init__(self):
        self.video_detector = VideoDeepfakeDetector()
        self.audio_detector = AudioAuthenticityDetector()
        self.authority_registry = AuthorityRegistry()

    def evaluate_message(self, message_payload: Dict[str, Any]) -> Dict[str, Any]:
        broadcast_id = message_payload.get("broadcast_id", "MSG_UNKNOWN")
        claim_text = str(message_payload.get("claim_text", ""))
        sender_id = str(message_payload.get("sender_id", "anonymous"))
        claimed_authority = message_payload.get("claimed_authority")
        source_result = self.authority_registry.evaluate_source(sender_id, claimed_authority)
        signature_result = DigitalSignatureManager.evaluate(
            source_result.get("public_key_hex"),
            claim_text,
            message_payload.get("digital_signature_hex"),
        )
        video_result = self.video_detector.evaluate_video_or_frames(
            frame_paths=message_payload.get("frame_paths"),
        )
        audio_result = self.audio_detector.evaluate_audio(
            audio_filename=message_payload.get("audio_filename"),
        )
        metadata_result = MetadataAnalyzer.analyze_image_or_payload(
            metadata_dict=message_payload.get("metadata") or {},
        )
        context_result = ContextConsistencyChecker.evaluate(claim_text=claim_text)

        checks = {
            "video": video_result,
            "audio": audio_result,
            "authority": source_result,
            "signature": signature_result,
            "metadata": metadata_result,
            "context": context_result,
        }
        signature_state = "valid_signature" if signature_result.get("is_valid") else "missing_or_invalid"
        summary = (
            "Unverified: a signature check alone does not establish an official alert. "
            "No current authoritative source and timestamp were provided."
        )
        return {
            "broadcast_id": broadcast_id,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "authenticity_score": None,
            "classification": "UNVERIFIED",
            "verification_status": "unverified",
            "meets_firewall_threshold": False,
            "firewall_status": "QUARANTINED_FOR_REVIEW",
            "evidence_status": {
                "signature": signature_state,
                "authority_registry": "simulated" if source_result.get("is_simulated") else "unverified",
                "current_authoritative_source": "not_provided",
            },
            "component_scores": {
                "video_authenticity": video_result.get("authenticity_score"),
                "audio_authenticity": audio_result.get("authenticity_score"),
                "authority_reputation": None,
                "digital_signature": signature_result.get("score"),
                "metadata_integrity": metadata_result.get("score"),
                "context_consistency": None,
            },
            "detailed_checks": checks,
            "weights_used": {},
            "readable_summary": summary,
            "is_simulated_evaluation": False,
        }
