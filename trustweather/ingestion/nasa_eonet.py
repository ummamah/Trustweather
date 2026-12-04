"""NASA Earth Observatory Natural Event Tracker (EONET v3) free connector."""
from typing import Any, Dict, List
from trustweather.config import settings
from trustweather.ingestion.base import BaseConnector

class NASAEonetConnector(BaseConnector):
    """Fetches real-time natural hazard events (storms, floods, wildfires) from NASA EONET."""

    BASE_URL = "https://eonet.gsfc.nasa.gov/api/v3/events"

    def __init__(self, cache_ttl: int = settings.CACHE_TTL_SECONDS):
        super().__init__(name="nasa_eonet", cache_ttl=cache_ttl)

    def fetch(self, status: str = "open", limit: int = 20) -> Dict[str, Any]:
        """Fetch open natural disaster events globally with geographic coordinates."""
        cache_key = f"nasa_eonet_{status}_{limit}"
        cached = self.get_from_cache(cache_key)
        if cached:
            return cached

        params = {"status": status, "limit": limit}
        raw = self.execute_http_get(self.BASE_URL, params=params)
        if raw and "events" in raw:
            normalized = self._normalize_events(raw["events"])
            self.save_to_cache(cache_key, normalized)
            return normalized

        fallback = self._generate_fallback()
        self.save_to_cache(cache_key, fallback)
        return fallback

    def _normalize_events(self, events: List[Dict[str, Any]]) -> Dict[str, Any]:
        parsed = []
        for ev in events:
            categories = [c.get("title", "") for c in ev.get("categories", [])]
            geometry = ev.get("geometry", [])
            latest_coord = None
            if geometry:
                # EONET returns [lon, lat]
                coords = geometry[-1].get("coordinates")
                if coords and len(coords) >= 2:
                    latest_coord = {"longitude": coords[0], "latitude": coords[1]}

            parsed.append({
                "id": ev.get("id"),
                "title": ev.get("title"),
                "categories": categories,
                "coordinates": latest_coord,
                "sources": [s.get("url") for s in ev.get("sources", [])],
                "date": geometry[-1].get("date") if geometry else None,
            })

        return {
            "source": "NASA EONET v3 (Live)",
            "status": "online",
            "is_simulated": False,
            "total_events": len(parsed),
            "events": parsed,
        }

    def _generate_fallback(self) -> Dict[str, Any]:
        """Offline snapshot of typical active hazards including Indian Ocean cyclonic activity."""
        sample_events = [
            {
                "id": "EONET_2026_CYC_01",
                "title": "Severe Cyclonic Storm - Bay of Bengal / Telangana Inundation",
                "categories": ["Severe Storms", "Floods"],
                "coordinates": {"latitude": 17.3850, "longitude": 78.4867},
                "sources": ["https://eonet.gsfc.nasa.gov/sample/cyclone"],
                "date": "2026-11-03T04:00:00Z",
            },
            {
                "id": "EONET_2026_FL_02",
                "title": "Musi River Basin Flash Flood Advisory",
                "categories": ["Floods"],
                "coordinates": {"latitude": 17.3712, "longitude": 78.5085},
                "sources": ["https://eonet.gsfc.nasa.gov/sample/flood"],
                "date": "2026-11-03T05:30:00Z",
            }
        ]
        return {
            "source": "NASA EONET (Cached Disaster Snapshot)",
            "status": "cached_benchmark",
            "is_simulated": True,
            "total_events": len(sample_events),
            "events": sample_events,
        }

