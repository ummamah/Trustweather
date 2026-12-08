"""Open-Meteo weather API connector."""
import time
import math
from typing import Any, Dict

from trustweather.config import settings
from trustweather.ingestion.base import BaseConnector, item_freshness


class OpenMeteoConnector(BaseConnector):
    """Fetch current weather and hourly forecast with explicit provenance."""

    BASE_URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, cache_ttl: int = settings.CACHE_TTL_SECONDS):
        super().__init__(name="open_meteo", cache_ttl=cache_ttl)

    def fetch(
        self,
        latitude: float = settings.TARGET_LATITUDE,
        longitude: float = settings.TARGET_LONGITUDE,
        force_cyclone_scenario: bool = False,
    ) -> Dict[str, Any]:
        if force_cyclone_scenario:
            return self._generate_demo_scenario(latitude, longitude)

        cache_key = f"open_meteo_{latitude}_{longitude}"
        cached = self.read_cache(cache_key)
        if cached and time.time() - cached[1] < self.cache_ttl:
            return self.cache_result(cached[0], cached[1])

        params = {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": [
                "temperature_2m",
                "relative_humidity_2m",
                "precipitation",
                "surface_pressure",
                "wind_speed_10m",
                "wind_gusts_10m",
            ],
            "current": [
                "temperature_2m",
                "relative_humidity_2m",
                "precipitation",
                "surface_pressure",
                "wind_speed_10m",
                "wind_gusts_10m",
            ],
            "timezone": "UTC",
        }
        raw = self.execute_http_get(self.BASE_URL, params=params)
        if raw and isinstance(raw.get("current"), dict):
            normalized = self._normalize_live(raw, latitude, longitude)
            self.save_to_cache(cache_key, normalized)
            return normalized

        if cached:
            return self.cache_result(cached[0], cached[1], failed=True)
        return self.unavailable("Open-Meteo", self.BASE_URL, "weather_observation") | {
            "coordinates": {"latitude": latitude, "longitude": longitude},
            "current": {},
            "hourly_forecast": {"time": [], "precipitation_mm": [], "wind_speed_kmh": [], "temperature_c": []},
        }

    def _normalize_live(self, raw: Dict[str, Any], lat: float, lon: float) -> Dict[str, Any]:
        current = raw["current"]
        hourly = raw.get("hourly", {})
        observed_at = current.get("time")
        retrieved_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        def number(value):
            try:
                parsed = float(value)
                return parsed if math.isfinite(parsed) else None
            except (TypeError, ValueError):
                return None

        def numeric_series(value):
            if not isinstance(value, list):
                return []
            return [number(entry) for entry in value[:24]]

        rain = number(current.get("precipitation"))
        freshness = item_freshness(observed_at, 2 * 60 * 60)
        return {
            "source": "Open-Meteo",
            "source_url": self.BASE_URL,
            "evidence_type": "weather_observation",
            "status": "stale" if freshness == "stale" else "live",
            "availability": "live",
            "is_simulated": False,
            "is_stale": freshness == "stale",
            "freshness": freshness,
            "observed_at": observed_at if isinstance(observed_at, str) else None,
            "timestamp": observed_at if isinstance(observed_at, str) else None,
            "retrieved_at": retrieved_at,
            "location": {
                "name": settings.TARGET_CITY_NAME,
                "latitude": lat,
                "longitude": lon,
            },
            "coordinates": {"latitude": lat, "longitude": lon},
            "current": {
                "precipitation_mm": rain,
                "temperature_c": number(current.get("temperature_2m")),
                "relative_humidity_pct": number(current.get("relative_humidity_2m")),
                "wind_speed_kmh": number(current.get("wind_speed_10m")),
                "wind_gusts_kmh": number(current.get("wind_gusts_10m")),
                "surface_pressure_hpa": number(current.get("surface_pressure")),
            },
            "hourly_forecast": {
                "time": hourly.get("time", [])[:24] if isinstance(hourly.get("time"), list) else [],
                "precipitation_mm": numeric_series(hourly.get("precipitation")),
                "wind_speed_kmh": numeric_series(hourly.get("wind_speed_10m")),
                "temperature_c": numeric_series(hourly.get("temperature_2m")),
            },
            "weather_warning": (
                "Elevated precipitation reading; confirm with official meteorological guidance."
                if rain is not None and rain > 50
                else None
            ),
        }

    def _generate_demo_scenario(self, lat: float, lon: float) -> Dict[str, Any]:
        """Return synthetic values only for an explicitly requested demo scenario."""
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return {
            "source": "TrustWeather synthetic demo scenario",
            "source_url": None,
            "evidence_type": "weather_observation",
            "status": "simulated",
            "availability": "simulated",
            "is_simulated": True,
            "is_stale": False,
            "observed_at": None,
            "timestamp": now,
            "retrieved_at": now,
            "location": {
                "name": settings.TARGET_CITY_NAME,
                "latitude": lat,
                "longitude": lon,
            },
            "coordinates": {"latitude": lat, "longitude": lon},
            "current": {
                "precipitation_mm": 115.0,
                "temperature_c": 23.5,
                "relative_humidity_pct": 94.0,
                "wind_speed_kmh": 65.0,
                "wind_gusts_kmh": 84.5,
                "surface_pressure_hpa": 988.0,
            },
            "hourly_forecast": {"time": [], "precipitation_mm": [], "wind_speed_kmh": [], "temperature_c": []},
            "weather_warning": "DEMO ONLY: synthetic cyclone scenario; not an observation or public warning.",
        }
