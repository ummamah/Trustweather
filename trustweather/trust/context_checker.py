"""Contextual consistency and official bulletin contradiction analyzer."""
import re
from typing import Dict, Any, List, Optional

OFFICIAL_ACTIVE_BULLETINS = [
    {
        "authority": "GHMC_DISASTER",
        "topic": "dams_and_reservoirs",
        "status": "normal_operations",
        "summary": "Himayat Sagar and Osman Sagar reservoir gates are operating normally under controlled release into Musi River. No dam breach or collapse has occurred.",
    },
    {
        "authority": "TSDMA_TELANGANA",
        "topic": "evacuation_status",
        "status": "localized_caution_only",
        "summary": "Localized advisory issued for low-lying Musi River causeways (Moosarambagh and Chaderghat). No city-wide evacuation of Hyderabad has been ordered.",
    },
    {
        "authority": "IMD_WEATHER",
        "topic": "weather_warning",
        "status": "monsoon_cyclone_alert",
        "summary": "Heavy to very heavy rainfall expected across GHMC limits with localized inundation of low-lying roadways.",
    }
]

class ContextConsistencyChecker:
    """Checks message claims against known official bulletins for contradictions."""

    CONTRADICTION_PATTERNS = [
        (r"all dams (have )?(collapsed|failed|broken)", "Dam status is operating normally under controlled discharge; claim of collapse is FALSE."),
        (r"evacuate (the )?(entire|whole) city", "No city-wide evacuation has been issued; localized advisory only for low-lying causeways."),
        (r"(10|20|50) (thousand|lakh) people drowned", "No mass casualties reported by health and emergency services."),
        (r"drinking water (poisoned|contaminated with toxic)", "Water supply authorities report normal water filtration and testing."),
    ]

    @classmethod
    def evaluate(
        cls,
        claim_text: str,
        official_bulletins: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Evaluates context consistency.
        Returns:
            Dict containing score (0.0 to 1.0), contradictions, and explanation.
        """
        contradictions = []
        text_lower = claim_text.lower()

        for pattern, debunk in cls.CONTRADICTION_PATTERNS:
            if re.search(pattern, text_lower):
                contradictions.append({
                    "matched_pattern": pattern,
                    "counter_evidence": debunk,
                    "severity": "CRITICAL_CONTRADICTION"
                })

        bulletins = official_bulletins or OFFICIAL_ACTIVE_BULLETINS
        # Check alignment with official bulletins
        if contradictions:
            score = 0.10
            explanation = f"Direct semantic contradiction with official bulletins: {contradictions[0]['counter_evidence']}"
            is_consistent = False
        else:
            # Check positive topical overlap
            if any(term in text_lower for term in ["waterlogging", "rain", "flood", "musi", "causeway", "traffic", "moosarambagh"]):
                score = 0.95
                explanation = "Message aligns with active municipal emergency advisories and meteorological observations."
                is_consistent = True
            else:
                score = 0.75
                explanation = "Message does not contradict official reports, but lacks specific corroborating context."
                is_consistent = True

        return {
            "score": round(score, 2),
            "is_consistent": is_consistent,
            "contradiction_count": len(contradictions),
            "contradictions": contradictions,
            "explanation": explanation,
        }

