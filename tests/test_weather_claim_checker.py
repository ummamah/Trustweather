import pytest

from trustweather.intelligence.weather_claim_checker import compare_weather_claim


def test_weather_claim_matching_live_observation():
    result = compare_weather_claim(
        "Rainfall",
        48.0,
        "Hyderabad",
        "Hyderabad",
        {
            "status": "online",
            "is_simulated": False,
            "source": "Open-Meteo API (Live)",
            "timestamp": "2026-12-04T12:00",
            "current": {"precipitation_mm": 55.0},
        },
    )
    assert result["status"] == "matches_current_observation"
    assert result["observed_value"] == 55.0
    assert result["difference"] == 7.0


def test_weather_claim_mismatch_is_not_a_fake_verdict():
    result = compare_weather_claim(
        "Wind speed",
        100.0,
        "Hyderabad",
        "Hyderabad",
        {
            "status": "online",
            "is_simulated": False,
            "current": {"wind_speed_kmh": 20.0},
        },
    )
    assert result["status"] == "differs_from_current_observation"


@pytest.mark.parametrize(
    ("location", "telemetry", "expected_status"),
    [
        ("Warangal", {"status": "online", "current": {"temperature_c": 30}}, "location_mismatch"),
        ("Hyderabad", {"status": "cached_benchmark", "is_simulated": True}, "simulated_data"),
        ("Hyderabad", {"status": "stale", "is_stale": True}, "stale_data"),
        ("Hyderabad", {"status": "online", "is_simulated": False, "current": {}}, "reading_unavailable"),
    ],
)
def test_weather_claim_requires_matching_location_and_live_reading(location, telemetry, expected_status):
    result = compare_weather_claim("Temperature", 30.0, location, "Hyderabad", telemetry)
    assert result["status"] == expected_status


def test_weather_claim_rejects_non_finite_values():
    with pytest.raises(ValueError):
        compare_weather_claim("Rainfall", float("nan"), "Hyderabad", "Hyderabad", {})
