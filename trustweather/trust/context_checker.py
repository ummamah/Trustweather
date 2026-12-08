"""Conservative context status: no live official evidence is configured."""
from typing import Any, Dict, List, Optional


class ContextConsistencyChecker:
    """Avoids keyword-based true/false claims without current cited evidence."""

    @classmethod
    def evaluate(
        cls,
        claim_text: str,
        official_bulletins: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        cited_bulletins = [
            bulletin for bulletin in (official_bulletins or [])
            if bulletin.get("source_url") and bulletin.get("published_at")
        ]
        return {
            "status": "unverified",
            "score": None,
            "is_consistent": None,
            "contradiction_count": 0,
            "contradictions": [],
            "evidence": [
                {
                    "source_url": bulletin["source_url"],
                    "published_at": bulletin["published_at"],
                }
                for bulletin in cited_bulletins
            ],
            "explanation": (
                "A current, authoritative source with a timestamp has not been supplied; "
                "the claim remains unverified."
            ),
        }
