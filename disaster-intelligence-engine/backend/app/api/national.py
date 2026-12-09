"""National weather and official-alert overview for the prototype dashboard."""

import asyncio
import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import get_settings

router = APIRouter(prefix="/api/national", tags=["national intelligence"])
settings = get_settings()

# Representative state/UT capital-area points, not district averages or boundaries.
STATE_LOCATIONS = (
    ("Andhra Pradesh", "state", "Amaravati", 16.5062, 80.6480),
    ("Arunachal Pradesh", "state", "Itanagar", 27.0844, 93.6053),
    ("Assam", "state", "Dispur", 26.1433, 91.7898),
    ("Bihar", "state", "Patna", 25.5941, 85.1376),
    ("Chhattisgarh", "state", "Raipur", 21.2514, 81.6296),
    ("Goa", "state", "Panaji", 15.4909, 73.8278),
    ("Gujarat", "state", "Gandhinagar", 23.2156, 72.6369),
    ("Haryana", "state", "Chandigarh", 30.7333, 76.7794),
    ("Himachal Pradesh", "state", "Shimla", 31.1048, 77.1734),
    ("Jharkhand", "state", "Ranchi", 23.3441, 85.3096),
    ("Karnataka", "state", "Bengaluru", 12.9716, 77.5946),
    ("Kerala", "state", "Thiruvananthapuram", 8.5241, 76.9366),
    ("Madhya Pradesh", "state", "Bhopal", 23.2599, 77.4126),
    ("Maharashtra", "state", "Mumbai", 19.0760, 72.8777),
    ("Manipur", "state", "Imphal", 24.8170, 93.9368),
    ("Meghalaya", "state", "Shillong", 25.5788, 91.8933),
    ("Mizoram", "state", "Aizawl", 23.7271, 92.7176),
    ("Nagaland", "state", "Kohima", 25.6751, 94.1086),
    ("Odisha", "state", "Bhubaneswar", 20.2961, 85.8245),
    ("Punjab", "state", "Chandigarh", 30.7333, 76.7794),
    ("Rajasthan", "state", "Jaipur", 26.9124, 75.7873),
    ("Sikkim", "state", "Gangtok", 27.3389, 88.6065),
    ("Tamil Nadu", "state", "Chennai", 13.0827, 80.2707),
    ("Telangana", "state", "Hyderabad", 17.3850, 78.4867),
    ("Tripura", "state", "Agartala", 23.8315, 91.2868),
    ("Uttar Pradesh", "state", "Lucknow", 26.8467, 80.9462),
    ("Uttarakhand", "state", "Dehradun", 30.3165, 78.0322),
    ("West Bengal", "state", "Kolkata", 22.5726, 88.3639),
    ("Andaman and Nicobar Islands", "union_territory", "Port Blair", 11.6234, 92.7265),
    ("Chandigarh", "union_territory", "Chandigarh", 30.7333, 76.7794),
    (
        "Dadra and Nagar Haveli and Daman and Diu",
        "union_territory",
        "Daman",
        20.3974,
        72.8328,
    ),
    ("Delhi", "union_territory", "New Delhi", 28.6139, 77.2090),
    ("Jammu and Kashmir", "union_territory", "Srinagar", 34.0837, 74.7973),
    ("Ladakh", "union_territory", "Leh", 34.1526, 77.5771),
    ("Lakshadweep", "union_territory", "Kavaratti", 10.5667, 72.6417),
    ("Puducherry", "union_territory", "Puducherry", 11.9416, 79.8083),
)

STATE_ALIASES = {
    "andaman & nicobar islands": "Andaman and Nicobar Islands",
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "j&k": "Jammu and Kashmir",
    "jammu & kashmir": "Jammu and Kashmir",
    "nct of delhi": "Delhi",
    "uttaranchal": "Uttarakhand",
}

_REPLAY_FILE = (
    Path(__file__).resolve().parents[2]
    / "trustweather"
    / "data"
    / "samples"
    / "citizen_reports_stream.json"
)


class ReportTriageRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    state: str | None = Field(default=None, max_length=80)


@lru_cache(maxsize=1)
def get_text_classifier():
    from trustweather.intelligence.text_classifier import DisasterTextClassifier

    return DisasterTextClassifier()


def _states_payload() -> list[dict[str, Any]]:
    return [
        {
            "name": name,
            "administrative_type": administrative_type,
            "representative_place": place,
            "latitude": latitude,
            "longitude": longitude,
        }
        for name, administrative_type, place, latitude, longitude in STATE_LOCATIONS
    ]


def _weather_label(code: int | None) -> str:
    if code is None:
        return "Unavailable"
    if code == 0:
        return "Clear"
    if code in (1, 2):
        return "Mainly clear / partly cloudy"
    if code == 3:
        return "Overcast"
    if code in (45, 48):
        return "Fog"
    if 51 <= code <= 57:
        return "Drizzle"
    if 61 <= code <= 67:
        return "Rain"
    if 71 <= code <= 77:
        return "Snow"
    if 80 <= code <= 82:
        return "Rain showers"
    if 85 <= code <= 86:
        return "Snow showers"
    if 95 <= code <= 99:
        return "Thunderstorm"
    return "Unknown weather code"


def _normalise_open_meteo_response(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        results = [payload]
    elif isinstance(payload, list):
        results = payload
    else:
        raise ValueError("Open-Meteo returned an unexpected response shape.")

    if len(results) != len(STATE_LOCATIONS):
        raise ValueError(
            f"Expected weather for {len(STATE_LOCATIONS)} representative points; "
            f"received {len(results)}."
        )

    observations: list[dict[str, Any]] = []
    for location, result in zip(STATE_LOCATIONS, results):
        if not isinstance(result, dict):
            raise ValueError("Open-Meteo returned a malformed location record.")
        current = result.get("current")
        if not isinstance(current, dict):
            raise ValueError("Open-Meteo response is missing current conditions.")

        state_name, administrative_type, place, latitude, longitude = location
        code = current.get("weather_code")
        observations.append(
            {
                "state": state_name,
                "administrative_type": administrative_type,
                "representative_place": place,
                "latitude": latitude,
                "longitude": longitude,
                "observed_at": current.get("time"),
                "temperature_c": current.get("temperature_2m"),
                "precipitation_mm": current.get("precipitation"),
                "wind_speed_kmh": current.get("wind_speed_10m"),
                "weather_code": code,
                "weather_label": _weather_label(code),
                "source": "Open-Meteo",
                "source_url": settings.open_meteo_forecast_url,
                "is_replay": False,
                "is_mock": False,
            }
        )
    return observations


async def fetch_national_weather() -> dict[str, Any]:
    locations = _states_payload()
    params = {
        "latitude": ",".join(str(item["latitude"]) for item in locations),
        "longitude": ",".join(str(item["longitude"]) for item in locations),
        "current": "temperature_2m,precipitation,wind_speed_10m,weather_code",
        "timezone": "Asia/Kolkata",
    }
    try:
        async with httpx.AsyncClient(
            timeout=15.0,
            headers={"User-Agent": settings.http_user_agent},
        ) as client:
            response = await client.get(settings.open_meteo_forecast_url, params=params)
            response.raise_for_status()
            observations = _normalise_open_meteo_response(response.json())
    except httpx.HTTPError as exc:
        return {
            "status": "unavailable",
            "error": f"{type(exc).__name__}: {exc}",
            "observations": [],
        }
    except ValueError as exc:
        return {
            "status": "invalid_response",
            "error": str(exc),
            "observations": [],
        }

    return {
        "status": "available",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "source": "Open-Meteo",
        "source_url": settings.open_meteo_forecast_url,
        "coverage_points": len(observations),
        "coverage_note": (
            "One representative capital-area point per state/UT; these readings "
            "are not district averages or official warnings."
        ),
        "observations": observations,
    }


def _clean_feed_text(value: str | None) -> str:
    if not value:
        return ""
    without_tags = re.sub(r"<[^>]*>", " ", html.unescape(value))
    return " ".join(without_tags.split())


def _safe_source_url(value: str | None, fallback: str) -> str:
    if not value:
        return fallback
    parsed = urlsplit(value)
    if parsed.scheme == "https" and parsed.netloc:
        return value
    return fallback


def _normalise_gdacs_response(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        raise ValueError("GDACS returned an unexpected response shape.")
    features = payload.get("features")
    if not isinstance(features, list):
        raise ValueError("GDACS response is missing its feature list.")

    events: list[dict[str, Any]] = []
    for feature in features:
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
            raise ValueError("GDACS returned a malformed event feature.")
        properties = feature["properties"]
        country_names = {
            str(name).strip().casefold()
            for name in str(properties.get("country") or "").split(",")
            if str(name).strip()
        }
        affected = properties.get("affectedcountries")
        if isinstance(affected, list):
            country_names.update(
                str(country.get("countryname") or "").strip().casefold()
                for country in affected
                if isinstance(country, dict)
            )
        if "india" not in country_names:
            continue

        geometry = feature.get("geometry")
        coordinates = geometry.get("coordinates") if isinstance(geometry, dict) else None
        latitude = longitude = None
        if (
            isinstance(coordinates, list)
            and len(coordinates) >= 2
            and isinstance(coordinates[0], (int, float))
            and isinstance(coordinates[1], (int, float))
        ):
            longitude, latitude = coordinates[0], coordinates[1]

        urls = properties.get("url")
        report_url = urls.get("report") if isinstance(urls, dict) else None
        events.append(
            {
                "event_id": str(properties.get("eventid") or ""),
                "event_type": str(properties.get("eventtype") or "unknown"),
                "title": _clean_feed_text(
                    str(properties.get("name") or properties.get("eventname") or "GDACS event")
                ),
                "alert_level": properties.get("alertlevel"),
                "country": properties.get("country"),
                "is_current": str(properties.get("iscurrent", "")).casefold() == "true",
                "from_date": properties.get("fromdate"),
                "to_date": properties.get("todate"),
                "latitude": latitude,
                "longitude": longitude,
                "source": "GDACS",
                "source_url": _safe_source_url(report_url, settings.gdacs_eventlist_url),
                "verification_status": "source_reference",
                "is_replay": False,
                "is_mock": False,
            }
        )
    return events


async def fetch_gdacs_events() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(
            timeout=15.0,
            headers={"User-Agent": settings.http_user_agent},
        ) as client:
            response = await client.get(settings.gdacs_eventlist_url)
            response.raise_for_status()
            events = _normalise_gdacs_response(response.json())
    except httpx.HTTPError as exc:
        return {
            "status": "unavailable",
            "error": f"{type(exc).__name__}: {exc}",
            "events": [],
        }
    except ValueError as exc:
        return {
            "status": "invalid_response",
            "error": str(exc),
            "events": [],
        }

    return {
        "status": "available",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "source": "GDACS",
        "source_url": settings.gdacs_eventlist_url,
        "event_count": len(events),
        "events": events,
        "note": "GDACS is an event reference source, not an official Indian warning authority.",
    }


def _state_from_text(text: str) -> str | None:
    normalised = text.casefold()
    matches: set[str] = set()
    for name, *_ in STATE_LOCATIONS:
        if re.search(rf"(?<!\w){re.escape(name.casefold())}(?!\w)", normalised):
            matches.add(name)
    for alias, canonical in STATE_ALIASES.items():
        if re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", normalised):
            matches.add(canonical)
    return next(iter(matches)) if len(matches) == 1 else None


async def fetch_imd_alerts() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(
            timeout=15.0,
            headers={"User-Agent": settings.http_user_agent},
        ) as client:
            response = await client.get(settings.imd_cap_rss_url)
            response.raise_for_status()
            root = ET.fromstring(response.content)
    except httpx.HTTPError as exc:
        return {
            "status": "unavailable",
            "error": f"{type(exc).__name__}: {exc}",
            "alerts": [],
        }
    except ET.ParseError as exc:
        return {
            "status": "invalid_response",
            "error": f"IMD CAP feed XML could not be parsed: {exc}",
            "alerts": [],
        }

    alerts: list[dict[str, Any]] = []
    for item in root.findall(".//item")[:100]:
        title = _clean_feed_text(item.findtext("title"))
        description = _clean_feed_text(item.findtext("description"))
        link = _clean_feed_text(item.findtext("link"))
        published_at = _clean_feed_text(item.findtext("pubDate"))
        location_text = f"{title} {description}"
        alerts.append(
            {
                "title": title or "IMD CAP item",
                "description": description,
                "source": "IMD CAP feed",
                "source_url": _safe_source_url(link, settings.imd_cap_rss_url),
                "published_at": published_at or None,
                "state": _state_from_text(location_text),
                "verification_status": "source_attributed",
                "is_replay": False,
                "is_mock": False,
            }
        )

    return {
        "status": "available",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "source": "IMD CAP feed",
        "source_url": settings.imd_cap_rss_url,
        "alert_count": len(alerts),
        "alerts": alerts,
        "note": (
            "Feed attribution does not independently verify each claim. "
            "Unmapped alerts are not assigned to a state."
        ),
    }


def _load_replay_scenario() -> dict[str, Any]:
    with _REPLAY_FILE.open("r", encoding="utf-8") as scenario_file:
        scenario = json.load(scenario_file)
    if not scenario.get("is_simulated") or not isinstance(scenario.get("reports"), list):
        raise ValueError("Bundled replay scenario must be explicitly marked simulated.")

    reports = scenario["reports"]
    localities: dict[str, int] = {}
    for report in reports:
        locality = str(report.get("locality") or "Unspecified")
        localities[locality] = localities.get(locality, 0) + 1
    return {
        "scenario_name": "Hyderabad flood report replay",
        "is_replay": True,
        "is_mock": True,
        "report_count": len(reports),
        "incident_type": "flood",
        "state": "Telangana",
        "localities": [
            {"name": name, "report_count": count}
            for name, count in sorted(localities.items(), key=lambda item: (-item[1], item[0]))
        ],
        "evidence_note": (
            "Bundled synthetic reports for demonstration only. Counts are not live "
            "observations and no calibrated incident probability is produced."
        ),
        "reports": reports,
    }


def _demo_incidents() -> list[dict[str, Any]]:
    scenario = _load_replay_scenario()
    return [
        {
            "incident_id": "REPLAY-HYD-FLOOD-001",
            "event_type": scenario["incident_type"],
            "state": scenario["state"],
            "report_count": scenario["report_count"],
            "localities": scenario["localities"],
            "status": "replay_scenario",
            "is_replay": True,
            "is_mock": True,
            "confidence": None,
        }
    ]


@router.get("/dashboard")
async def national_dashboard(
    demo: bool = Query(default=False, description="Include bundled, clearly labelled replay data.")
) -> dict[str, Any]:
    weather_result, alert_result, gdacs_result = await asyncio.gather(
        fetch_national_weather(),
        fetch_imd_alerts(),
        fetch_gdacs_events(),
    )
    observations = weather_result.get("observations", [])
    alerts = alert_result.get("alerts", [])

    alerts_by_state: dict[str, list[dict[str, Any]]] = {}
    for alert in alerts:
        state_name = alert.get("state")
        if state_name:
            alerts_by_state.setdefault(state_name, []).append(alert)

    states: list[dict[str, Any]] = []
    for state in _states_payload():
        state_name = state["name"]
        observation = next(
            (entry for entry in observations if entry["state"] == state_name),
            None,
        )
        states.append(
            {
                **state,
                "weather": observation,
                "official_alert_count": len(alerts_by_state.get(state_name, [])),
            }
        )

    demo_incidents = _demo_incidents() if demo else []
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "coverage": {
            "states_and_union_territories": len(states),
            "weather_points_available": len(observations),
            "official_alerts": len(alerts),
            "gdacs_event_references": len(gdacs_result.get("events", [])),
        },
        "sources": {
            "weather": weather_result,
            "imd_cap": alert_result,
            "gdacs": gdacs_result,
        },
        "gdacs_events": gdacs_result.get("events", []),
        "states": states,
        "incidents": demo_incidents,
        "demo": {
            "enabled": demo,
            "notice": (
                "Replay data is synthetic and clearly separated from live source data."
                if demo
                else None
            ),
        },
    }


@router.get("/states")
def national_states() -> dict[str, Any]:
    return {
        "count": len(STATE_LOCATIONS),
        "coverage_note": "Representative capital-area points; no district boundaries are bundled.",
        "states": _states_payload(),
    }


@router.post("/triage")
def triage_report(request: ReportTriageRequest) -> dict[str, Any]:
    known_states = {name for name, *_ in STATE_LOCATIONS}
    if request.state and request.state not in known_states:
        raise HTTPException(status_code=422, detail="Select a state or union territory from the national list.")

    result = get_text_classifier().classify(request.text)
    state = request.state or _state_from_text(request.text)
    return {
        "analysis_status": "experimental",
        "classification": result["event_type"],
        "is_disaster_candidate": result["is_disaster"],
        "model_confidence": result["confidence"],
        "class_probabilities": result["class_probabilities"],
        "state": state,
        "location_status": (
            "user_selected"
            if request.state
            else "matched_from_text"
            if state
            else "not_identified"
        ),
        "model": "main-branch synthetic-data text triage checkpoint",
        "persisted": False,
        "warning": (
            "Experimental text triage only. The model was trained on synthetic/demo "
            "data; its confidence is not calibrated and does not verify an incident."
        ),
    }


@router.get("/demo/scenario")
def demo_scenario() -> dict[str, Any]:
    return _load_replay_scenario()
