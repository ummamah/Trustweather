"""Compare a reported current weather value with target-city telemetry."""
import math
from typing import Any, Dict

WEATHER_METRICS = {
    "Rainfall": ("precipitation_mm", "mm", 10.0),
    "Wind speed": ("wind_speed_kmh", "km/h", 15.0),
    "Temperature": ("temperature_c", "°C", 3.0),
    "Surface pressure": ("surface_pressure_hpa", "hPa", 7.0),
}


def compare_weather_claim(
    metric: str,
    reported_value: float,
    reported_location: str,
    target_location: str,
    telemetry: Dict[str, Any],
) -> Dict[str, Any]:
    """Compare a current, same-city claim without treating mismatch as proof of fraud."""
    if metric not in WEATHER_METRICS:
        raise ValueError(f"Unsupported weather metric: {metric}")
    if not math.isfinite(reported_value):
        raise ValueError("Reported weather value must be finite.")

    field, unit, tolerance = WEATHER_METRICS[metric]
    result = {
        "metric": metric,
        "unit": unit,
        "reported_value": reported_value,
        "observed_value": None,
        "difference": None,
        "tolerance": tolerance,
        "source": telemetry.get("source", "Unknown"),
        "timestamp": telemetry.get("timestamp"),
    }

    if reported_location.strip().casefold() != target_location.strip().casefold():
        result["status"] = "location_mismatch"
        return result
    if telemetry.get("is_simulated") or telemetry.get("status") == "simulated":
        result["status"] = "simulated_data"
        return result
    if telemetry.get("is_stale") or telemetry.get("status") in {"stale", "cached"}:
        result["status"] = "stale_data"
        return result
    if telemetry.get("status") not in {"live", "online"}:
        result["status"] = "reading_unavailable"
        return result

    current = telemetry.get("current", {})
    observed_value = current.get(field)
    if observed_value is None:
        result["status"] = "reading_unavailable"
        return result

    difference = abs(reported_value - float(observed_value))
    result["observed_value"] = float(observed_value)
    result["difference"] = round(difference, 2)
    result["status"] = (
        "matches_current_observation"
        if difference <= tolerance
        else "differs_from_current_observation"
    )
    return result
