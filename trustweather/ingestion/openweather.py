"""Optional OpenWeatherMap connector."""
import time
from typing import Any, Dict, Optional

from trustweather.config import settings
from trustweather.ingestion.base import BaseConnector, item_freshness


class OpenWeatherConnector(BaseConnector):
    """Fetch OpenWeather data only when its API key is configured."""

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
        if not self.is_configured():
            return {
                "source": "OpenWeatherMap",
                "source_url": self.BASE_URL,
                "evidence_type": "weather_observation",
                "status": "disabled",
                "availability": "disabled",
                "is_simulated": False,
                "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "configured": False,
                "message": "OPENWEATHER_API_KEY is not configured.",
            }

        cache_key = f"openweather_{latitude}_{longitude}"
        cached = self.read_cache(cache_key)
        if cached and time.time() - cached[1] < self.cache_ttl:
            return self.cache_result(cached[0], cached[1])

        raw = self.execute_http_get(
            self.BASE_URL,
            params={
                "lat": latitude,
                "lon": longitude,
                "appid": self.api_key,
                "units": "metric",
            },
        )
        if raw and isinstance(raw.get("main"), dict):
            weather = (raw.get("weather") or [{}])[0]
            observed_at = raw.get("dt")
            if isinstance(observed_at, (int, float)):
                observed_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(observed_at))
            freshness = item_freshness(observed_at, 2 * 60 * 60)
            result = {
                "source": "OpenWeatherMap",
                "source_url": self.BASE_URL,
                "evidence_type": "weather_observation",
                "status": "stale" if freshness == "stale" else "live",
                "availability": "live",
                "is_simulated": False,
                "is_stale": freshness == "stale",
                "freshness": freshness,
                "observed_at": observed_at,
                "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "location": {
                    "name": settings.TARGET_CITY_NAME,
                    "latitude": latitude,
                    "longitude": longitude,
                },
                "coordinates": {"latitude": latitude, "longitude": longitude},
                "current": {
                    "temperature_c": raw["main"].get("temp"),
                    "relative_humidity_pct": raw["main"].get("humidity"),
                    "surface_pressure_hpa": raw["main"].get("pressure"),
                    "wind_speed_kmh": (raw.get("wind") or {}).get("speed", 0) * 3.6,
                    "weather_description": weather.get("description", ""),
                },
            }
            self.save_to_cache(cache_key, result)
            return result
        if cached:
            return self.cache_result(cached[0], cached[1], failed=True)
        return self.unavailable("OpenWeatherMap", self.BASE_URL, "weather_observation")
