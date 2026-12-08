"""Intelligence Fusion Layer: Combines multi-source telemetry into unified emergency confidence."""
import time
import math
from typing import Dict, Any, List, Optional
from trustweather.config import settings
from trustweather.fusion.schemas import (
    ThreatLevel,
    PhysicalIncidentRecord,
    InformationThreatRecord,
    RumorToRealityCard,
    UnifiedEmergencyFeed,
)
from trustweather.fusion.firewall import EmergencyMessageFirewall

class MultimodalFusionEngine:
    """Multimodal fusion engine synthesizing weather, citizen, social, and trust signals."""

    def __init__(
        self,
        weight_weather: float = settings.WEIGHT_FUSION_WEATHER,
        weight_citizen: float = settings.WEIGHT_FUSION_CITIZEN,
        weight_social: float = settings.WEIGHT_FUSION_SOCIAL,
        weight_reputation: float = settings.WEIGHT_FUSION_REPUTATION,
        weight_geo: float = settings.WEIGHT_FUSION_GEOGRAPHY,
    ):
        self.weights = {
            "weather": weight_weather,
            "citizen": weight_citizen,
            "social": weight_social,
            "reputation": weight_reputation,
            "geography": weight_geo,
        }
        if any(not math.isfinite(weight) or weight < 0 for weight in self.weights.values()):
            raise ValueError("Fusion weights must be finite, non-negative numbers.")
        total_weight = sum(self.weights.values())
        if total_weight <= 0:
            raise ValueError("At least one fusion weight must be greater than zero.")
        self.weights = {
            signal: weight / total_weight
            for signal, weight in self.weights.items()
        }
        self.firewall = EmergencyMessageFirewall()

    def calculate_incident_confidence(
        self,
        weather_signal: float,      # [0.0 - 1.0]
        citizen_signal: float,      # [0.0 - 1.0]
        social_signal: float,       # [0.0 - 1.0]
        reputation_signal: float,   # [0.0 - 1.0]
        geo_signal: float,          # [0.0 - 1.0]
    ) -> float:
        """
        Calculates unified emergency confidence:
        Confidence = w_w * S_w + w_c * S_c + w_s * S_s + w_r * S_r + w_g * S_g
        """
        conf = (
            self.weights["weather"] * weather_signal +
            self.weights["citizen"] * citizen_signal +
            self.weights["social"] * social_signal +
            self.weights["reputation"] * reputation_signal +
            self.weights["geography"] * geo_signal
        )
        return round(float(conf) * 100.0, 1)

    def synthesize_emergency_feed(
        self,
        intelligence_results: Dict[str, Any],
        weather_telemetry: Dict[str, Any],
        emergency_broadcasts: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Synthesizes physical incidents and checks information threats through the firewall.
        Produces complete operational emergency feed.
        """
        physical_incidents: List[PhysicalIncidentRecord] = []
        info_threats: List[InformationThreatRecord] = []
        rumor_cards: List[RumorToRealityCard] = []

        # 1. Process Physical Disaster Incidents from Module 2
        for inc in intelligence_results.get("incidents", []):
            rep_count = inc.get("report_count", 0)
            is_simulated = bool(weather_telemetry.get("is_simulated")) or bool(inc.get("is_simulated"))
            threat_lvl = ThreatLevel.UNVERIFIED

            phys_rec = PhysicalIncidentRecord(
                incident_id=inc.get("incident_id", "INC_01"),
                event_type=inc.get("event_type", "flood"),
                threat_level=threat_lvl,
                confidence_pct=None,
                locality=inc.get("locality", "Location unavailable"),
                coordinates=inc.get("centroid"),
                citizen_reports_count=rep_count,
                media_evidence_count=inc.get("media_evidence_count", 0),
                weather_corroboration=(
                    "Experimental or citizen evidence only; no authoritative confirmation is linked."
                ),
                timestamp=time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                status="simulated" if is_simulated else "unverified",
                verification_status="simulation" if is_simulated else "unverified",
            )
            physical_incidents.append(phys_rec)

        # 2. Process Emergency Broadcasts through Firewall (Module 1 / Firewall)
        firewall_passed = 0
        firewall_quarantined = 0

        if emergency_broadcasts:
            for bcast in emergency_broadcasts:
                res = self.firewall.process_message(bcast)
                if res["is_released"]:
                    firewall_passed += 1
                else:
                    firewall_quarantined += 1
                    if res.get("threat_record"):
                        info_threats.append(InformationThreatRecord(**res["threat_record"]))
                    if res.get("rumor_card"):
                        rumor_cards.append(RumorToRealityCard(**res["rumor_card"]))

        feed = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "weights_used": self.weights,
            "total_physical_incidents": len(physical_incidents),
            "total_information_threats": len(info_threats),
            "physical_incidents": [p.model_dump() for p in physical_incidents],
            "information_threats": [t.model_dump() for t in info_threats],
            "rumor_reality_cards": [r.model_dump() for r in rumor_cards],
            "firewall_statistics": {
                "threshold": self.firewall.threshold,
                "passed_count": firewall_passed,
                "quarantined_count": firewall_quarantined,
            },
        }
        return feed
