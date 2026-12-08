"""Trust Engine API routes: deepfake check, audio check, full trust evaluation, signature tools."""
import json
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from trustweather.config import settings
from trustweather.trust.trust_engine import EmergencyTrustEngine
from trustweather.trust.digital_signatures import DigitalSignatureManager
from trustweather.trust.authority_registry import AuthorityRegistry

router = APIRouter(prefix="/trust", tags=["Trust Engine"])

engine = EmergencyTrustEngine()
registry = AuthorityRegistry()


class BroadcastPayload(BaseModel):
    broadcast_id: str = "EVAL_001"
    sender_id: str
    claimed_authority: Optional[str] = None
    claim_text: str
    digital_signature_hex: Optional[str] = None
    video_filename: Optional[str] = None
    audio_filename: Optional[str] = None
    metadata: Optional[dict] = Field(default_factory=dict)


def _require_debug_tools():
    if not settings.DEBUG:
        raise HTTPException(
            status_code=404,
            detail="Demo signing utilities are disabled outside DEBUG mode.",
        )


@router.post("/evaluate", summary="Full Trust Engine evaluation of an emergency broadcast")
def evaluate_broadcast(payload: BroadcastPayload):
    """Evaluate authenticity of an emergency message across all 6 trust dimensions."""
    report = engine.evaluate_message(payload.model_dump())
    return report


@router.get("/keypair/generate", summary="Generate a demo Ed25519 keypair for signing")
def generate_keypair():
    """Generate a fresh Ed25519 keypair for demo purposes."""
    _require_debug_tools()
    priv, pub = DigitalSignatureManager.generate_keypair()
    return {
        "private_key_hex": priv,
        "public_key_hex": pub,
        "notice": "DEMO ONLY — Never share or commit private keys.",
    }


@router.post("/signature/sign", summary="Sign a message with a demo private key")
def sign_message(private_key_hex: str, message: str):
    _require_debug_tools()
    sig = DigitalSignatureManager.sign_message(private_key_hex, message)
    return {"signature_hex": sig, "message": message}


@router.post("/signature/verify", summary="Verify Ed25519 signature")
def verify_signature(public_key_hex: str, message: str, signature_hex: str):
    _require_debug_tools()
    valid = DigitalSignatureManager.verify_signature(public_key_hex, message, signature_hex)
    return {"is_valid": valid, "message": message}


@router.get("/authority/{authority_id}", summary="Lookup authority in simulated registry")
def lookup_authority(authority_id: str):
    res = registry.evaluate_source(sender_id=authority_id)
    return res

