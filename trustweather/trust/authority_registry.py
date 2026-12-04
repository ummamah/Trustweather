"""Simulated Official Authority Registry and Identity Verifier.
Explicit Notice: All authority credentials and public keys in this registry are simulated
for platform demonstration, testing, and research purposes.
"""
import json
from pathlib import Path
from typing import Dict, Any, Optional
from trustweather.config import settings

class AuthorityRegistry:
    """Manages and verifies identities of simulated emergency authorities."""

    def __init__(self, registry_file: Optional[Path] = None):
        self.registry_file = registry_file or settings.AUTHORITY_REGISTRY_PATH
        self._registry_data = self._load_registry()

    def _load_registry(self) -> Dict[str, Any]:
        if not self.registry_file.exists():
            return {"simulation": True, "authorities": {}}
        try:
            with open(self.registry_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"simulation": True, "authorities": {}}

    def get_authority(self, authority_id: str) -> Optional[Dict[str, Any]]:
        """Lookup authority by ID."""
        auths = self._registry_data.get("authorities", {})
        return auths.get(authority_id)

    def find_by_handle_or_id(self, identifier: str) -> Optional[Dict[str, Any]]:
        """Matches authority by exact ID or recognized social handle."""
        ident_lower = identifier.lower().strip()
        auths = self._registry_data.get("authorities", {})
        
        # Check by ID
        for aid, data in auths.items():
            if aid.lower() == ident_lower:
                return data
            # Check handles
            for handle in data.get("official_handles", []):
                if handle.lower() == ident_lower:
                    return data
            # Check domain
            if data.get("official_domain", "").lower() in ident_lower:
                return data
        return None

    def evaluate_source(self, sender_id: str, claimed_authority: Optional[str] = None) -> Dict[str, Any]:
        """
        Evaluates source authenticity.
        Returns:
            Dict containing score (0.0 to 1.0), authority match, and explanation.
        """
        target = claimed_authority or sender_id
        matched = self.find_by_handle_or_id(target)
        
        if matched and matched.get("verified_status"):
            tier = matched.get("trust_tier", "standard")
            tier_scores = {
                "national_apex": 1.0,
                "meteorological_apex": 1.0,
                "state_apex": 0.95,
                "municipal_responder": 0.90,
                "law_enforcement": 0.90,
            }
            score = tier_scores.get(tier, 0.85)
            return {
                "is_registered_authority": True,
                "authority_id": matched.get("authority_id"),
                "name": matched.get("name"),
                "trust_tier": tier,
                "score": score,
                "public_key_hex": matched.get("ed25519_public_key_hex"),
                "is_simulated": True,
                "simulation_notice": "SIMULATED AUTHORITY CREDENTIAL",
                "explanation": f"Source matched verified official entity: {matched.get('name')} ({matched.get('authority_id')})."
            }

        return {
            "is_registered_authority": False,
            "authority_id": None,
            "name": None,
            "trust_tier": "unregistered_public",
            "score": 0.15,
            "public_key_hex": None,
            "is_simulated": True,
            "simulation_notice": "SIMULATED SOURCE EVALUATION",
            "explanation": f"Source '{sender_id}' is not in the verified authority registry. Treated as unverified third-party/citizen source."
        }

