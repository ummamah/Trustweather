"""Emergency Trust Engine: Combines multi-factor verification into a 0-100 authenticity score."""
import time
from typing import Dict, Any, List, Optional
from trustweather.config import settings
from trustweather.trust.video_detector import VideoDeepfakeDetector
from trustweather.trust.audio_detector import AudioAuthenticityDetector
from trustweather.trust.authority_registry import AuthorityRegistry
from trustweather.trust.digital_signatures import DigitalSignatureManager
from trustweather.trust.metadata_analyzer import MetadataAnalyzer
from trustweather.trust.context_checker import ContextConsistencyChecker

class EmergencyTrustEngine:
    """Evaluates the trustworthiness and authenticity of emergency broadcasts and media."""

    def __init__(self):
        self.video_detector = VideoDeepfakeDetector()
        self.audio_detector = AudioAuthenticityDetector()
        self.authority_registry = AuthorityRegistry()
        self.weights = {
            "video": settings.WEIGHT_VIDEO_MANIPULATION,      # 0.25
            "audio": settings.WEIGHT_AUDIO_AUTHENTICITY,      # 0.20
            "authority": settings.WEIGHT_AUTHORITY_SOURCE,    # 0.15
            "signature": settings.WEIGHT_DIGITAL_SIGNATURE,   # 0.15
            "metadata": settings.WEIGHT_METADATA_INTEGRITY,   # 0.10
            "context": settings.WEIGHT_CONTEXT_CONSISTENCY,   # 0.15
        }

    def evaluate_message(self, message_payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Evaluates a complete emergency broadcast payload.
        Returns:
            Structured JSON report with 0-100 score, classification, and explanation.
        """
        broadcast_id = message_payload.get("broadcast_id", "MSG_UNKNOWN")
        claim_text = message_payload.get("claim_text", "")
        sender_id = message_payload.get("sender_id", "anonymous")
        claimed_authority = message_payload.get("claimed_authority")
        sig_hex = message_payload.get("digital_signature_hex")
        metadata_dict = message_payload.get("metadata", {})
        video_fn = message_payload.get("video_filename")
        audio_fn = message_payload.get("audio_filename")
        frame_paths = message_payload.get("frame_paths")

        # 1. Authority Source Check
        src_res = self.authority_registry.evaluate_source(sender_id, claimed_authority)
        pub_key = src_res.get("public_key_hex")

        # 2. Digital Signature Verification
        sig_res = DigitalSignatureManager.evaluate(pub_key, claim_text, sig_hex)

        # 3. Video Manipulation Check
        vid_res = self.video_detector.evaluate_video_or_frames(
            frame_paths=frame_paths,
            video_metadata=message_payload if video_fn else None,
        )

        # 4. Audio Authenticity Check
        aud_res = self.audio_detector.evaluate_audio(audio_filename=audio_fn)

        # 5. Metadata Integrity Check
        meta_res = MetadataAnalyzer.analyze_image_or_payload(metadata_dict=metadata_dict)

        # 6. Context Consistency Check
        ctx_res = ContextConsistencyChecker.evaluate(claim_text=claim_text)

        # Composite Scoring
        # Video score is authenticity (1.0 - manip_prob)
        s_video = vid_res["authenticity_score"]
        # Audio score is authenticity (1.0 - synth_prob)
        s_audio = aud_res["authenticity_score"]
        s_auth = src_res["score"]
        s_sig = sig_res["score"]
        s_meta = meta_res["score"]
        s_ctx = ctx_res["score"]

        composite = (
            self.weights["video"] * s_video +
            self.weights["audio"] * s_audio +
            self.weights["authority"] * s_auth +
            self.weights["signature"] * s_sig +
            self.weights["metadata"] * s_meta +
            self.weights["context"] * s_ctx
        )
        authenticity_score = round(composite * 100.0, 1)

        # Classification rubric
        if authenticity_score >= settings.TRUST_THRESHOLD_TRUSTED:
            classification = "TRUSTED"
        elif authenticity_score >= settings.TRUST_THRESHOLD_SUSPICIOUS:
            classification = "SUSPICIOUS"
        else:
            classification = "FAKE"

        # Check for Firewall Release Gate (threshold >= 95.0)
        meets_firewall = (authenticity_score >= settings.FIREWALL_THRESHOLD) and sig_res["is_valid"]

        # Human-readable summary
        summary_lines = [
            f"Authenticity Score: {authenticity_score}/100 [{classification}]",
            f"Firewall Gatekeeper: {'RELEASED (TRUSTED)' if meets_firewall else 'HOLD / QUARANTINED'}",
            f"- Video Check: {'PASSED' if not vid_res['is_manipulated'] else 'FLAGGED'} (Manip Prob: {vid_res['manipulation_probability']:.1%})",
            f"- Audio Check: {'PASSED' if not aud_res['is_synthetic'] else 'FLAGGED'} (Synthetic Prob: {aud_res['synthetic_probability']:.1%})",
            f"- Authority: {src_res['explanation']}",
            f"- Cryptographic Signature: {'VALID Ed25519' if sig_res['is_valid'] else 'UNVERIFIED / MISSING'}",
            f"- Context: {ctx_res['explanation']}",
        ]
        readable_summary = "\n".join(summary_lines)

        return {
            "broadcast_id": broadcast_id,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "authenticity_score": authenticity_score,
            "classification": classification,
            "meets_firewall_threshold": meets_firewall,
            "firewall_status": "RELEASED_TO_PUBLIC" if meets_firewall else "QUARANTINED_FOR_REVIEW",
            "component_scores": {
                "video_authenticity": round(s_video, 2),
                "audio_authenticity": round(s_audio, 2),
                "authority_reputation": round(s_auth, 2),
                "digital_signature": round(s_sig, 2),
                "metadata_integrity": round(s_meta, 2),
                "context_consistency": round(s_ctx, 2),
            },
            "detailed_checks": {
                "video": vid_res,
                "audio": aud_res,
                "authority": src_res,
                "signature": sig_res,
                "metadata": meta_res,
                "context": ctx_res,
            },
            "weights_used": self.weights,
            "readable_summary": readable_summary,
            "is_simulated_evaluation": True,
        }

