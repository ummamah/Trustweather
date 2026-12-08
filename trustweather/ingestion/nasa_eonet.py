"""NASA EONET connector for natural-event reference data."""
import time
import math
from typing import Any, Dict, List

from trustweather.config import settings
from trustweather.ingestion.base import BaseConnector, item_freshness


class NASAEonetConnector(BaseConnector):
    """Fetch natural-event metadata; EONET is not an official alert authority."""

    BASE_URL = "https://eonet.gsfc.nasa.gov/api/v3/events"

    def __init__(self, cache_ttl: int = settings.CACHE_TTL_SECONDS):
        super().__init__(name="nasa_eonet", cache_ttl=cache_ttl)

    def fetch(self, status: str = "open", limit: int = 20) -> Dict[str, Any]:
        if status not in {"open", "closed", "all"}:
            raise ValueError("NASA EONET status must be open, closed, or all.")
        safe_limit = max(1, min(int(limit), 100))
        cache_key = f"nasa_eonet_{status}_{safe_limit}"
        cached = self.read_cache(cache_key)
        if cached and time.time() - cached[1] < self.cache_ttl:
            return self.cache_result(cached[0], cached[1])

        raw = self.execute_http_get(self.BASE_URL, params={"status": status, "limit": safe_limit})
        if raw and isinstance(raw.get("events"), list):
            result = self._normalize_events(raw["events"])
            self.save_to_cache(cache_key, result)
            return result

        if cached:
            return self.cache_result(cached[0], cached[1], failed=True)
        result = self.unavailable("NASA EONET", self.BASE_URL, "natural_event_reference")
        result.update({"total_events": 0, "events": []})
        return result

    def _normalize_events(self, events: List[Dict[str, Any]]) -> Dict[str, Any]:
        retrieved_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        parsed = []
        seen = set()
        for event in events:
            if not isinstance(event, dict):
                continue
            event_id = str(event.get("id") or "")
            if not event_id or event_id in seen:
                continue
            seen.add(event_id)
            geometry = event.get("geometry")
            geometry = geometry if isinstance(geometry, list) else []
            latest = geometry[-1] if geometry else {}
            latest = latest if isinstance(latest, dict) else {}
            coords = latest.get("coordinates")
            location = None
            if isinstance(coords, list) and len(coords) >= 2:
                try:
                    longitude, latitude = float(coords[0]), float(coords[1])
                    if -180 <= longitude <= 180 and -90 <= latitude <= 90:
                        location = {"latitude": latitude, "longitude": longitude}
                except (TypeError, ValueError):
                    location = None
            source_links = [
                source.get("url") for source in event.get("sources", [])
                if isinstance(source, dict) and isinstance(source.get("url"), str)
            ] if isinstance(event.get("sources"), list) else []
            categories = [
                category.get("title") for category in event.get("categories", [])
                if isinstance(category, dict) and category.get("title")
            ] if isinstance(event.get("categories"), list) else []
            item_url = source_links[0] if source_links else self.BASE_URL
            observed_at = latest.get("date")
            freshness = item_freshness(observed_at, 24 * 60 * 60)
            parsed.append({
                "id": event_id,
                "title": str(event.get("title") or "Untitled natural event"),
                "event_type": "natural_event",
                "evidence_type": "natural_event_reference",
                "source": "NASA EONET",
                "source_url": item_url,
                "source_links": source_links,
                "categories": categories,
                "location": location,
                "locality": None,
                "published_at": None,
                "observed_at": observed_at,
                "retrieved_at": retrieved_at,
                "status": "stale" if freshness == "stale" else "live",
                "availability": "live",
                "is_simulated": False,
                "is_stale": freshness == "stale",
                "freshness": freshness,
                "verification_status": "unverified",
            })
        return {
            "source": "NASA EONET",
            "source_url": self.BASE_URL,
            "evidence_type": "natural_event_reference",
            "status": "live",
            "availability": "live",
            "is_simulated": False,
            "is_stale": False,
            "retrieved_at": retrieved_at,
            "total_events": len(parsed),
            "events": parsed,
        }

    @staticmethod
    def filter_nearby(
        events: List[Dict[str, Any]],
        latitude: float = settings.TARGET_LATITUDE,
        longitude: float = settings.TARGET_LONGITUDE,
        radius_km: float = 250.0,
    ) -> List[Dict[str, Any]]:
        """Return geolocated events within the configured regional context."""
        selected = []
        center_lat = math.radians(latitude)
        center_lon = math.radians(longitude)
        for event in events:
            location = event.get("location") or {}
            try:
                event_lat = float(location["latitude"])
                event_lon = float(location["longitude"])
            except (KeyError, TypeError, ValueError):
                continue
            lat_delta = math.radians(event_lat - latitude)
            lon_delta = math.radians(event_lon - longitude)
            haversine = (
                math.sin(lat_delta / 2) ** 2
                + math.cos(center_lat) * math.cos(math.radians(event_lat))
                * math.sin(lon_delta / 2) ** 2
            )
            distance_km = 6371.0088 * 2 * math.asin(min(1.0, math.sqrt(haversine)))
            if distance_km <= radius_km:
                selected.append({
                    **event,
                    "location": {
                        **location,
                        "target_region": settings.TARGET_CITY_NAME,
                    },
                    "distance_from_target_km": round(distance_km, 1),
                    "target_region_radius_km": radius_km,
                })
        return selected
