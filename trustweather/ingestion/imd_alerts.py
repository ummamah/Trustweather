"""Optional authenticated connector for official IMD warning API responses."""
import time
from typing import Any, Dict, List
from urllib.parse import urlparse

from trustweather.config import settings
from trustweather.ingestion.base import BaseConnector, item_freshness


class IMDAlertsConnector(BaseConnector):
    """Fetch IMD alerts only when its official API endpoint and credentials are configured."""

    def __init__(self, cache_ttl: int = 300):
        super().__init__(name="imd_alerts", cache_ttl=cache_ttl)

    def fetch(self) -> Dict[str, Any]:
        endpoint = settings.IMD_ALERTS_URL
        if not endpoint or not settings.IMD_API_KEY or not settings.IMD_API_BEARER_TOKEN:
            result = self.unavailable(
                "India Meteorological Department (IMD)",
                endpoint or "https://api.imd.gov.in/public/api_reference.html",
                "official_alert",
            )
            result.update({
                "status": "disabled",
                "availability": "disabled",
                "message": (
                    "Configure IMD_ALERTS_URL, IMD_API_KEY, and IMD_API_BEARER_TOKEN. "
                    "IMD API keys are bound to an approved static server IP."
                ),
                "alerts": [],
            })
            return result
        parsed_endpoint = urlparse(endpoint)
        if (
            parsed_endpoint.scheme != "https"
            or parsed_endpoint.hostname != "api.imd.gov.in"
            or parsed_endpoint.username
            or parsed_endpoint.password
        ):
            result = self.unavailable(
                "India Meteorological Department (IMD)",
                "https://api.imd.gov.in/public/api_reference.html",
                "official_alert",
            )
            result["error"] = "IMD_ALERTS_URL must be an HTTPS endpoint on api.imd.gov.in."
            return result

        cached = self.read_cache(endpoint)
        if cached and time.time() - cached[1] < self.cache_ttl:
            return self.cache_result(cached[0], cached[1])

        raw = self.execute_http_get(
            endpoint,
            headers={
                "X-API-KEY": settings.IMD_API_KEY,
                "Authorization": f"Bearer {settings.IMD_API_BEARER_TOKEN}",
                "Accept": "application/json",
            },
        )
        if raw is not None:
            alerts = raw.get("data") if isinstance(raw.get("data"), list) else raw.get("alerts")
            if isinstance(alerts, list):
                result = self._normalize(alerts, endpoint)
                self.save_to_cache(endpoint, result)
                return result
            self.last_error = "IMD API response did not contain a recognized alerts list."

        if cached:
            return self.cache_result(cached[0], cached[1], failed=True)
        result = self.unavailable("India Meteorological Department (IMD)", endpoint, "official_alert")
        result["alerts"] = []
        return result

    def _normalize(self, alerts: List[Dict[str, Any]], endpoint: str) -> Dict[str, Any]:
        retrieved_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        normalized = []
        seen = set()
        for index, alert in enumerate(alerts):
            if not isinstance(alert, dict):
                continue
            alert_id = str(alert.get("id") or alert.get("alert_id") or index)
            if alert_id in seen:
                continue
            seen.add(alert_id)
            title = alert.get("title") or alert.get("warning") or alert.get("message")
            if not isinstance(title, str) or not title.strip():
                continue
            published_at = (
                alert.get("issued_at")
                or alert.get("issued")
                or alert.get("updated_at")
                or alert.get("date")
            )
            freshness = item_freshness(published_at, 24 * 60 * 60)
            supplied_url = alert.get("url")
            source_url = supplied_url if (
                isinstance(supplied_url, str)
                and urlparse(supplied_url).scheme == "https"
                and urlparse(supplied_url).hostname
                and (
                    urlparse(supplied_url).hostname == "gov.in"
                    or urlparse(supplied_url).hostname.endswith(".gov.in")
                )
            ) else endpoint
            latitude = self._coordinate(alert.get("latitude"), -90, 90)
            longitude = self._coordinate(alert.get("longitude"), -180, 180)
            if latitude is None or longitude is None:
                latitude, longitude = None, None
            normalized.append({
                "id": alert_id,
                "title": title.strip(),
                "description": str(alert.get("description") or alert.get("message") or title),
                "event_type": str(alert.get("event_type") or alert.get("hazard") or "official_alert"),
                "evidence_type": "official_alert",
                "source": "India Meteorological Department (IMD)",
                "source_url": source_url,
                "location": {
                    "name": alert.get("district") or alert.get("location") or alert.get("state"),
                    "latitude": latitude,
                    "longitude": longitude,
                },
                "locality": alert.get("district") or alert.get("location"),
                "published_at": published_at,
                "observed_at": alert.get("observed_at"),
                "retrieved_at": retrieved_at,
                "status": "stale" if freshness == "stale" else "live",
                "availability": "live",
                "is_simulated": False,
                "is_stale": freshness == "stale",
                "freshness": freshness,
                "verification_status": "official_source",
            })
        return {
            "source": "India Meteorological Department (IMD)",
            "source_url": endpoint,
            "evidence_type": "official_alert",
            "status": "live",
            "availability": "live",
            "is_simulated": False,
            "is_stale": False,
            "retrieved_at": retrieved_at,
            "alerts": normalized,
        }

    @staticmethod
    def _coordinate(value: Any, minimum: float, maximum: float):
        try:
            coordinate = float(value)
        except (TypeError, ValueError):
            return None
        return coordinate if minimum <= coordinate <= maximum else None
