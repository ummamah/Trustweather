"""Optional OpenWeatherMap connector (only activates if OPENWEATHER_API_KEY is configured)."""
from typing import Any, Dict, Optional
from trustweather.config import settings
from trustweather.ingestion.base import BaseConnector

class OpenWeatherConnector(BaseConnector):
    """Optional connector for OpenWeatherMap OneCall/Current API."""

    BASE_URL = "https://api.openweathermap.org/data/2.5/weather"

    def __init__(self, api_key: Optional[str] = settings.OPENWEATHER_API_KEY):
        super().__init__(name="openweather", cache_ttl=settings.CACHE_TTL_SECONDS)
        self.api_key = api_key

    def is_configured(self) -> bool:
        return bool(self.api_key and len(self.api_key.strip()) > 5)

    def fetch(
        self,
        latitude: float = settings.TARGET_LATITUDE,
        longitude: float = settings.TARGET_LONGITUDE,
    ) -> Dict[str, Any]:
        """Fetch weather data if key is available, or return inactive status."""
        if not self.is_configured():
            return {
                "source": "OpenWeatherMap",
                "status": "disabled",
                "configured": False,
                "message": "No OPENWEATHER_API_KEY configured in environment. Using free Open-Meteo source instead.",
            }

        cache_key = f"openweather_{latitude}_{longitude}"
        cached = self.get_from_cache(cache_key)
        if cached:
            return cached

        params = {
            "lat": latitude,
            "lon": longitude,
            "appid": self.api_key,
            "units": "metric",
        }
        raw = self.execute_http_get(self.BASE_URL, params=params)
        if raw and "main" in raw:
            normalized = {
                "source": "OpenWeatherMap API",
                "status": "online",
                "configured": True,
                "current": {
                    "temperature_c": raw["main"].get("temp"),
                    "relative_humidity_pct": raw["main"].get("humidity"),
                    "surface_pressure_hpa": raw["main"].get("pressure"),
                    "wind_speed_kmh": raw.get("wind", {}).get("speed", 0) * 3.6,
                    "weather_description": raw.get("weather", [{}])[0].get("description", ""),
                },
            }
            self.save_to_cache(cache_key, normalized)
            return normalized

        return {
            "source": "OpenWeatherMap",
            "status": "error_or_offline",
            "configured": True,
            "message": "Could not connect to OpenWeatherMap. Falling back to Open-Meteo.",
        }

