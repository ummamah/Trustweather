"""Module 3: Intelligence Fusion Layer & Emergency Message Firewall."""
from trustweather.fusion.schemas import (
    ThreatLevel,
    VerificationStatus,
    RumorToRealityCard,
    PhysicalIncidentRecord,
    InformationThreatRecord,
    UnifiedEmergencyFeed,
)
from trustweather.fusion.firewall import EmergencyMessageFirewall
from trustweather.fusion.fusion_engine import MultimodalFusionEngine

__all__ = [
    "ThreatLevel",
    "VerificationStatus",
    "RumorToRealityCard",
    "PhysicalIncidentRecord",
    "InformationThreatRecord",
    "UnifiedEmergencyFeed",
    "EmergencyMessageFirewall",
    "MultimodalFusionEngine",
]

