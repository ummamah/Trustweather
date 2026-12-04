"""Replay connector for citizen distress feeds and social media posts."""
import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from trustweather.config import settings
from trustweather.ingestion.base import BaseConnector

class ReplayConnector(BaseConnector):
    """Replays realistic citizen reports, 112 emergency messages, and social media feeds."""

    def __init__(self, data_file: Optional[Path] = None):
        super().__init__(name="replay_connector")
        self.data_file = data_file or (settings.SAMPLES_DIR / "citizen_reports_stream.json")

    def fetch(
        self,
        locality: Optional[str] = None,
        event_type: Optional[str] = None,
        limit: int = 50,
    ) -> Dict[str, Any]:
        """Fetch citizen & social feeds from local recorded stream with optional filtering."""
        if not self.data_file.exists():
            return {
                "source": "Replay Connector",
                "status": "empty",
                "total_loaded": 0,
                "reports": [],
            }

        reports: List[Dict[str, Any]] = []
        if self.data_file.suffix == ".json":
            with open(self.data_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                reports = data if isinstance(data, list) else data.get("reports", [])
        elif self.data_file.suffix == ".csv":
            with open(self.data_file, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    reports.append(dict(row))

        filtered = reports
        if locality:
            filtered = [r for r in filtered if locality.lower() in str(r.get("locality", "")).lower() or locality.lower() in str(r.get("text", "")).lower()]
        if event_type:
            filtered = [r for r in filtered if str(r.get("event_type", "")).lower() == event_type.lower()]

        return {
            "source": f"Replay Connector ({self.data_file.name})",
            "status": "active",
            "is_simulated": True,
            "total_available": len(reports),
            "matched_count": len(filtered),
            "reports": filtered[:limit],
        }

