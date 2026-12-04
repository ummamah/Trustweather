"""Ed25519 digital signature signing and verification module.
Uses the standard cryptography library for cryptographic integrity.
"""
from typing import Tuple, Dict, Any, Union, Optional
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.exceptions import InvalidSignature

class DigitalSignatureManager:
    """Ed25519 cryptographic signature utility for official emergency advisories."""

    @staticmethod
    def generate_keypair() -> Tuple[str, str]:
        """
        Generates a new Ed25519 keypair.
        Returns:
            (private_key_hex, public_key_hex)
        """
        priv = ed25519.Ed25519PrivateKey.generate()
        pub = priv.public_key()
        
        priv_bytes = priv.private_bytes_raw()
        pub_bytes = pub.public_bytes_raw()
        
        return priv_bytes.hex(), pub_bytes.hex()

    @staticmethod
    def sign_message(private_key_hex: str, message: Union[str, bytes]) -> str:
        """Sign message using Ed25519 private key. Returns signature as hex string."""
        if isinstance(message, str):
            message = message.encode("utf-8")
        priv_bytes = bytes.fromhex(private_key_hex)
        priv = ed25519.Ed25519PrivateKey.from_private_bytes(priv_bytes)
        signature = priv.sign(message)
        return signature.hex()

    @staticmethod
    def verify_signature(
        public_key_hex: str,
        message: Union[str, bytes],
        signature_hex: str
    ) -> bool:
        """
        Verify an Ed25519 signature against the message and public key.
        Returns True if valid, False otherwise.
        """
        if not public_key_hex or not signature_hex or not message:
            return False
        if isinstance(message, str):
            message = message.encode("utf-8")
        try:
            pub_bytes = bytes.fromhex(public_key_hex)
            sig_bytes = bytes.fromhex(signature_hex)
            pub = ed25519.Ed25519PublicKey.from_public_bytes(pub_bytes)
            pub.verify(sig_bytes, message)
            return True
        except (InvalidSignature, ValueError, Exception):
            return False

    @classmethod
    def evaluate(cls, public_key_hex: str, message: str, signature_hex: Optional[str]) -> Dict[str, Any]:
        """Evaluates cryptographic signature score (1.0 for valid, 0.0 otherwise)."""
        if not signature_hex:
            return {
                "has_signature": False,
                "is_valid": False,
                "score": 0.0,
                "explanation": "No digital signature provided with emergency message."
            }
        
        is_valid = cls.verify_signature(public_key_hex, message, signature_hex)
        return {
            "has_signature": True,
            "is_valid": is_valid,
            "score": 1.0 if is_valid else 0.0,
            "explanation": "Valid Ed25519 digital signature verified against authority public key." if is_valid else "Digital signature verification failed or signature corrupted."
        }
