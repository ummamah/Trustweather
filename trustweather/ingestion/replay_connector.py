"""Explicit demo-only connector for bundled synthetic citizen reports."""
import csv
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from trustweather.config import settings
from trustweather.ingestion.base import BaseConnector


class ReplayConnector(BaseConnector):
    """Loads only local demo reports; never represents them as live public reports."""

    def __init__(self, data_file: Optional[Path] = None):
        super().__init__(name="replay_connector")
        self.data_file = data_file or (settings.SAMPLES_DIR / "citizen_reports_stream.json")

    def fetch(
        self,
        locality: Optional[str] = None,
        event_type: Optional[str] = None,
        limit: int = 50,
        include_demo: bool = False,
    ) -> Dict[str, Any]:
        if not include_demo:
            return {
                "source": "Bundled synthetic demo reports",
                "source_url": None,
                "evidence_type": "citizen_submission",
                "status": "disabled",
                "availability": "disabled",
                "is_simulated": False,
                "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "total_available": 0,
                "matched_count": 0,
                "reports": [],
                "message": "Synthetic replay is disabled unless demo mode is explicitly enabled.",
            }
        if not self.data_file.exists():
            return {
                "source": "Bundled synthetic demo reports",
                "source_url": None,
                "evidence_type": "citizen_submission",
                "status": "unavailable",
                "availability": "unavailable",
                "is_simulated": True,
                "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "total_available": 0,
                "matched_count": 0,
                "reports": [],
            }

        with self.data_file.open("r", encoding="utf-8") as data_file:
            if self.data_file.suffix == ".json":
                raw_data = json.load(data_file)
                reports = raw_data if isinstance(raw_data, list) else raw_data.get("reports", [])
            elif self.data_file.suffix == ".csv":
                reports = [dict(row) for row in csv.DictReader(data_file)]
            else:
                reports = []

        filtered = reports
        if locality:
            needle = locality.casefold()
            filtered = [
                report for report in filtered
                if needle in str(report.get("locality", "")).casefold()
                or needle in str(report.get("text", "")).casefold()
            ]
        if event_type:
            filtered = [
                report for report in filtered
                if str(report.get("event_type", "")).casefold() == event_type.casefold()
            ]

        retrieved_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        normalized = []
        seen = set()
        for index, report in enumerate(filtered[:max(1, min(int(limit), 500))]):
            report_id = str(report.get("report_id") or report.get("id") or index)
            if report_id in seen:
                continue
            seen.add(report_id)
            normalized.append({
                **report,
                "id": report_id,
                "source": "TrustWeather bundled demo data",
                "source_url": None,
                "evidence_type": "citizen_submission",
                "published_at": report.get("timestamp"),
                "observed_at": report.get("timestamp"),
                "retrieved_at": retrieved_at,
                "status": "simulated",
                "availability": "simulated",
                "verification_status": "simulation",
                "is_simulated": True,
                "is_stale": False,
                "location": {
                    "name": report.get("locality"),
                    **(report.get("coordinates") or {}),
                },
            })
        return {
            "source": "TrustWeather bundled demo data",
            "source_url": None,
            "evidence_type": "citizen_submission",
            "status": "simulated",
            "availability": "simulated",
            "is_simulated": True,
            "retrieved_at": retrieved_at,
            "total_available": len(reports),
            "matched_count": len(normalized),
            "reports": normalized,
        }
