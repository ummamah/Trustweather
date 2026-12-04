"""Data schemas for incidents, threats, firewall, and Rumor-to-Reality cards."""
from enum import Enum
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

class ThreatLevel(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"

class VerificationStatus(str, Enum):
    DEBUNKED_FAKE = "Debunked Fake"
    SUSPICIOUS_UNDER_REVIEW = "Suspicious (Under Review)"
    OFFICIALLY_VERIFIED = "Officially Verified"

class RumorToRealityCard(BaseModel):
    """Public transparency card explaining viral claims vs verified reality."""
    card_id: str
    viral_claim: str
    source_count: int = 1
    verification_status: VerificationStatus
    deepfake_probability: float = Field(ge=0.0, le=1.0)
    official_confirmation: str
    reality_statement: str
    recommended_action: str
    timestamp: str

class PhysicalIncidentRecord(BaseModel):
    """Ground truth physical disaster incident."""
    incident_id: str
    event_type: str
    threat_level: ThreatLevel
    confidence_pct: float
    locality: str
    coordinates: Dict[str, float]
    citizen_reports_count: int
    media_evidence_count: int
    weather_corroboration: str
    timestamp: str

class InformationThreatRecord(BaseModel):
    """Information security threat (viral rumors, deepfakes, unverified claims)."""
    threat_id: str
    claimed_authority: str
    claim_text: str
    authenticity_score: float
    manipulation_probability: float
    firewall_status: str
    quarantine_reason: str
    rumor_card: Optional[RumorToRealityCard] = None
    timestamp: str

class UnifiedEmergencyFeed(BaseModel):
    """Complete platform situational awareness output."""
    timestamp: str
    physical_incidents: List[PhysicalIncidentRecord]
    information_threats: List[InformationThreatRecord]
    rumor_reality_cards: List[RumorToRealityCard]
    firewall_statistics: Dict[str, Any]

