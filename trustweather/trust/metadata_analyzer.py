"""Media metadata and container integrity analyzer."""
import os
from pathlib import Path
from typing import Dict, Any, List, Optional
from PIL import Image, ExifTags

SUSPICIOUS_SOFTWARE_SIGNATURES = [
    "deepfacelab",
    "roop",
    "faceswap",
    "photoshop",
    "premiere",
    "after effects",
    "capcut",
    "inshot",
    "virtual camera",
    "obs-virtualcam",
]

class MetadataAnalyzer:
    """Extracts container metadata, EXIF tags, and inspects software provenance markers."""

    @classmethod
    def analyze_image_or_payload(
        cls,
        image_path: Optional[Path] = None,
        metadata_dict: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Analyzes metadata from file EXIF or provided metadata dictionary.
        Returns:
            Dict containing score (0.0 to 1.0), flags, and explanation.
        """
        flags: List[str] = []
        software_detected = None
        device_model = None
        gps_present = False
        timestamp_mismatch = False

        # 1. Inspect explicit metadata dictionary if provided
        if metadata_dict:
            software_detected = metadata_dict.get("software")
            device_model = metadata_dict.get("device_model")
            gps_present = metadata_dict.get("gps_coordinates_present", False)
            timestamp_mismatch = metadata_dict.get("created_timestamp_mismatch", False)

            if software_detected:
                for sig in SUSPICIOUS_SOFTWARE_SIGNATURES:
                    if sig in software_detected.lower():
                        flags.append(f"Synthetic manipulation / editing tool detected in metadata: '{software_detected}'")

            if timestamp_mismatch:
                flags.append("Metadata creation timestamp deviates significantly from broadcast transmission time.")

        # 2. Inspect real file if provided
        if image_path and Path(image_path).exists():
            try:
                with Image.open(image_path) as img:
                    exif_data = img.getexif()
                    if exif_data:
                        for tag_id, value in exif_data.items():
                            tag_name = ExifTags.TAGS.get(tag_id, str(tag_id)).lower()
                            if "software" in tag_name:
                                software_detected = str(value)
                                for sig in SUSPICIOUS_SOFTWARE_SIGNATURES:
                                    if sig in software_detected.lower():
                                        flags.append(f"Editing software signature found in EXIF: '{software_detected}'")
                            if "model" in tag_name:
                                device_model = str(value)
                            if "gps" in tag_name:
                                gps_present = True
            except Exception:
                pass

        evidence_present = bool(metadata_dict) or bool(image_path and Path(image_path).is_file())
        score = None
        if evidence_present:
            score = max(0.05, min(1.0, 1.0 - 0.45 * len(flags)))

        return {
            "analysis_status": "analyzed" if evidence_present else "not_analyzed",
            "score": round(score, 2) if score is not None else None,
            "flags": flags,
            "software": software_detected,
            "device_model": device_model,
            "gps_present": gps_present,
            "explanation": (
                "Metadata was not supplied; absence is not evidence of manipulation."
                if not evidence_present
                else "Metadata flags: " + "; ".join(flags) if flags
                else "No manipulation indicators were found in the supplied metadata; this does not establish authenticity."
            ),
        }

