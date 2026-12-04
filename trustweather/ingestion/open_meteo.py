"""Open-Meteo free weather API connector (no API key required)."""
import time
from typing import Any, Dict, Optional
from trustweather.config import settings
from trustweather.ingestion.base import BaseConnector

class OpenMeteoConnector(BaseConnector):
    """Fetches real-time and forecast meteorological observations from Open-Meteo."""

    BASE_URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, cache_ttl: int = settings.CACHE_TTL_SECONDS):
        super().__init__(name="open_meteo", cache_ttl=cache_ttl)

    def fetch(
        self,
        latitude: float = settings.TARGET_LATITUDE,
        longitude: float = settings.TARGET_LONGITUDE,
        force_cyclone_scenario: bool = False,
    ) -> Dict[str, Any]:
        """
        Fetch hourly rainfall, temperature, windspeed, and surface pressure.
        Falls back to local offline synthetic meteorological data when disconnected.
        """
        cache_key = f"open_meteo_{latitude}_{longitude}_{force_cyclone_scenario}"
        cached = self.get_from_cache(cache_key)
        if cached:
            return cached

        if not force_cyclone_scenario:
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
                "timezone": "auto",
            }
            raw = self.execute_http_get(self.BASE_URL, params=params)
            if raw and "current" in raw:
                normalized = self._normalize_live(raw, latitude, longitude)
                self.save_to_cache(cache_key, normalized)
                return normalized

        # High-fidelity offline fallback / cyclone scenario
        fallback = self._generate_fallback(latitude, longitude, force_cyclone_scenario)
        self.save_to_cache(cache_key, fallback)
        return fallback

    def _normalize_live(self, raw: Dict[str, Any], lat: float, lon: float) -> Dict[str, Any]:
        current = raw.get("current", {})
        hourly = raw.get("hourly", {})
        return {
            "source": "Open-Meteo API (Live)",
            "status": "online",
            "is_simulated": False,
            "timestamp": current.get("time", time.strftime("%Y-%m-%dT%H:00:00Z")),
            "coordinates": {"latitude": lat, "longitude": lon},
            "current": {
                "precipitation_mm": float(current.get("precipitation", 0.0)),
                "temperature_c": float(current.get("temperature_2m", 28.0)),
                "relative_humidity_pct": float(current.get("relative_humidity_2m", 70.0)),
                "wind_speed_kmh": float(current.get("wind_speed_10m", 12.0)),
                "wind_gusts_kmh": float(current.get("wind_gusts_10m", 18.0)),
                "surface_pressure_hpa": float(current.get("surface_pressure", 1010.0)),
            },
            "hourly_forecast": {
                "time": hourly.get("time", [])[:24],
                "precipitation_mm": hourly.get("precipitation", [])[:24],
                "wind_speed_kmh": hourly.get("wind_speed_10m", [])[:24],
                "temperature_c": hourly.get("temperature_2m", [])[:24],
            },
            "weather_warning": "Heavy Precipitation Alert" if float(current.get("precipitation", 0.0)) > 50 else "Normal",
        }

    def _generate_fallback(self, lat: float, lon: float, is_cyclone: bool) -> Dict[str, Any]:
        """Provides realistic meteorological telemetry matching the target scenario."""
        if is_cyclone:
            precip = 115.0  # 115 mm heavy rainfall
            wind = 65.0    # 65 km/h gusts
            pressure = 988.0 # Low cyclone depression
            temp = 23.5
            warning = "CRITICAL: Severe Cyclonic Storm with Extreme Inundation Risk"
        else:
            precip = 14.5
            wind = 22.0
            pressure = 1008.0
            temp = 27.2
            warning = "MODERATE: Intermittent Thunderstorms"

        hours = [f"2026-11-03T{h:02d}:00:00Z" for h in range(24)]
        precip_series = [precip * (0.8 + 0.4 * (i % 5) / 5) for i in range(24)]
        wind_series = [wind * (0.85 + 0.3 * (i % 4) / 4) for i in range(24)]
        temp_series = [temp + ((i - 12) ** 2) / 60 for i in range(24)]

        return {
            "source": "Open-Meteo (Offline Cache / Benchmark Profile)",
            "status": "cached_benchmark",
            "is_simulated": True,
            "timestamp": time.strftime("%Y-%m-%dT%H:00:00Z"),
            "coordinates": {"latitude": lat, "longitude": lon},
            "current": {
                "precipitation_mm": precip,
                "temperature_c": temp,
                "relative_humidity_pct": 94.0 if is_cyclone else 78.0,
                "wind_speed_kmh": wind,
                "wind_gusts_kmh": wind * 1.3,
                "surface_pressure_hpa": pressure,
            },
            "hourly_forecast": {
                "time": hours,
                "precipitation_mm": precip_series,
                "wind_speed_kmh": wind_series,
                "temperature_c": temp_series,
            },
            "weather_warning": warning,
        }

