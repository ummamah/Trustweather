"""ReliefWeb API connector for attributable humanitarian news and reports."""
import time
from typing import Any, Dict

from trustweather.config import settings
from trustweather.ingestion.base import BaseConnector, item_freshness


class ReliefWebConnector(BaseConnector):
    """Fetch ReliefWeb report metadata; articles remain unverified claims."""

    BASE_URL = "https://api.reliefweb.int/v1/reports"

    def __init__(self, cache_ttl: int = settings.CACHE_TTL_SECONDS):
        super().__init__(name="reliefweb", cache_ttl=cache_ttl)

    def fetch(self, query: str = "Hyderabad Telangana", limit: int = 5) -> Dict[str, Any]:
        safe_limit = max(1, min(int(limit), 100))
        if not settings.RELIEFWEB_APPNAME:
            result = self.unavailable("ReliefWeb", self.BASE_URL, "news_article")
            result.update({
                "status": "disabled",
                "availability": "disabled",
                "message": "Configure a pre-approved RELIEFWEB_APPNAME to enable this API.",
                "count": 0,
                "reports": [],
            })
            return result
        cache_key = f"reliefweb_{query}_{safe_limit}"
        cached = self.read_cache(cache_key)
        if cached and time.time() - cached[1] < self.cache_ttl:
            return self.cache_result(cached[0], cached[1])

        params = {
            "appname": settings.RELIEFWEB_APPNAME,
            "query[value]": query,
            "limit": safe_limit,
            "profile": "minimal",
        }
        raw = self.execute_http_get(self.BASE_URL, params=params)
        if raw and isinstance(raw.get("data"), list):
            result = self._normalize_reports(raw["data"])
            self.save_to_cache(cache_key, result)
            return result

        if cached:
            return self.cache_result(cached[0], cached[1], failed=True)
        result = self.unavailable("ReliefWeb", self.BASE_URL, "news_article")
        result.update({"count": 0, "reports": []})
        return result

    def _normalize_reports(self, reports: list[Dict[str, Any]]) -> Dict[str, Any]:
        retrieved_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        items = []
        seen = set()
        for report in reports:
            fields = report.get("fields") if isinstance(report, dict) else None
            if not isinstance(fields, dict):
                continue
            report_id = str(report.get("id") or "")
            report_url = fields.get("url")
            title = fields.get("title")
            if not report_id or not isinstance(report_url, str) or not report_url.startswith("https://"):
                continue
            dedupe_key = report_id or report_url
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            report_dates = fields.get("date") or {}
            published_at = report_dates.get("original") if isinstance(report_dates, dict) else None
            source_created_at = report_dates.get("created") if isinstance(report_dates, dict) else None
            countries = fields.get("country") or []
            publishers = fields.get("source") or []
            location_names = [
                country.get("name") for country in countries
                if isinstance(country, dict) and country.get("name")
            ]
            freshness = item_freshness(published_at, 7 * 24 * 60 * 60)
            items.append({
                "id": report_id,
                "title": str(title or "Untitled ReliefWeb report"),
                "event_type": "news_article",
                "evidence_type": "news_article",
                "source": "ReliefWeb",
                "source_url": report_url,
                "publisher": "ReliefWeb",
                "original_publishers": [
                    source.get("name") for source in publishers
                    if isinstance(source, dict) and source.get("name")
                ],
                "location": {"name": ", ".join(location_names)} if location_names else None,
                "locality": None,
                "published_at": published_at,
                "source_created_at": source_created_at,
                "observed_at": None,
                "retrieved_at": retrieved_at,
                "status": "stale" if freshness == "stale" else "live",
                "availability": "live",
                "is_simulated": False,
                "is_stale": freshness == "stale",
                "freshness": freshness,
                "verification_status": "unverified",
            })
        return {
            "source": "ReliefWeb",
            "source_url": self.BASE_URL,
            "evidence_type": "news_article",
            "status": "live",
            "availability": "live",
            "is_simulated": False,
            "is_stale": False,
            "retrieved_at": retrieved_at,
            "count": len(items),
            "reports": items,
        }
