"""Configuration settings for TrustWeather AI platform."""
from pathlib import Path
from typing import Dict, Any, List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    """Central configuration for all TrustWeather AI modules."""
    APP_NAME: str = "TrustWeather AI"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    
    # Target Focus City (Default: Hyderabad, India)
    TARGET_CITY_NAME: str = "Hyderabad"
    TARGET_LATITUDE: float = 17.3850
    TARGET_LONGITUDE: float = 78.4867
    
    # Ingestion & Cache Settings
    CACHE_DIR: Path = BASE_DIR / "trustweather" / "data" / "cache"
    CACHE_TTL_SECONDS: int = 1800  # 30 minutes
    REQUEST_TIMEOUT_SECONDS: int = 10
    MAX_RETRY_ATTEMPTS: int = 3
    
    # Optional API Keys (defaults to None, purely optional)
    OPENWEATHER_API_KEY: str | None = None
    
    # Module 1: Trust Engine Thresholds & Weights
    TRUST_THRESHOLD_TRUSTED: float = 85.0
    TRUST_THRESHOLD_SUSPICIOUS: float = 50.0
    FIREWALL_THRESHOLD: float = 95.0
    
    WEIGHT_VIDEO_MANIPULATION: float = 0.25
    WEIGHT_AUDIO_AUTHENTICITY: float = 0.20
    WEIGHT_AUTHORITY_SOURCE: float = 0.15
    WEIGHT_DIGITAL_SIGNATURE: float = 0.15
    WEIGHT_METADATA_INTEGRITY: float = 0.10
    WEIGHT_CONTEXT_CONSISTENCY: float = 0.15
    
    # Module 3: Multimodal Intelligence Fusion Weights
    WEIGHT_FUSION_WEATHER: float = 0.35
    WEIGHT_FUSION_CITIZEN: float = 0.25
    WEIGHT_FUSION_SOCIAL: float = 0.20
    WEIGHT_FUSION_REPUTATION: float = 0.10
    WEIGHT_FUSION_GEOGRAPHY: float = 0.10
    
    # Paths
    GAZETTEER_PATH: Path = BASE_DIR / "trustweather" / "data" / "hyderabad_gazetteer.json"
    AUTHORITY_REGISTRY_PATH: Path = BASE_DIR / "trustweather" / "data" / "authority_registry.json"
    MODELS_WEIGHTS_DIR: Path = BASE_DIR / "trustweather" / "models" / "weights"
    SAMPLES_DIR: Path = BASE_DIR / "trustweather" / "data" / "samples"
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
for p in [settings.CACHE_DIR, settings.MODELS_WEIGHTS_DIR, settings.SAMPLES_DIR]:
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
