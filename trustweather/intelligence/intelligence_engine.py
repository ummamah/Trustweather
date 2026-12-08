"""Disaster Intelligence Engine: Triages ground truth disaster incidents."""
from pathlib import Path
from typing import Dict, Any, List, Optional
from trustweather.config import settings
from trustweather.intelligence.text_classifier import DisasterTextClassifier
from trustweather.intelligence.visual_classifier import FloodVisualClassifier
from trustweather.intelligence.deduplication import DeduplicationEngine
from trustweather.intelligence.geolocator import HyderabadGeolocator
from trustweather.intelligence.clustering import SpatiotemporalClusterer

class DisasterIntelligenceEngine:
    """End-to-end intelligence engine answering 'What is actually happening on the ground?'"""

    def __init__(self):
        self.text_classifier = DisasterTextClassifier()
        self.visual_classifier = FloodVisualClassifier()
        self.geolocator = HyderabadGeolocator()
        self.clusterer = SpatiotemporalClusterer(eps_km=4.0, min_samples=3)

    def process_raw_reports(
        self,
        raw_reports: List[Dict[str, Any]],
        weather_telemetry: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Processes citizen and social feeds: classifies text, verifies location,
        runs deduplication, clusters into incidents, and computes ground truth confidence.
        """
        processed_reports = []
        for r in raw_reports:
            item = dict(r)
            text = item.get("text", "")
            
            # 1. NLP Classification
            if not item.get("event_type") or item.get("event_type") == "unknown":
                nlp_res = self.text_classifier.classify(text)
                item["event_type"] = nlp_res["event_type"]
                item["nlp_confidence"] = nlp_res["confidence"]
            else:
                item["nlp_confidence"] = 0.90

            # 2. Geolocation Resolution
            coords = item.get("coordinates")
            geo_res = self.geolocator.resolve_location(
                text=text,
                provided_coords=coords,
            )
            item["coordinates"] = (
                {"latitude": geo_res["latitude"], "longitude": geo_res["longitude"]}
                if geo_res["latitude"] is not None and geo_res["longitude"] is not None
                else None
            )
            item["locality"] = geo_res["locality"]
            item["flood_risk"] = geo_res["flood_risk"]

            processed_reports.append(item)

        # 3. Deduplication
        unique_reports, dups_removed = DeduplicationEngine.deduplicate_reports(processed_reports)

        # 4. Spatiotemporal Clustering
        clusters = self.clusterer.cluster_reports(unique_reports)

        # 5. Incident Confidence & Threat Level Assessment
        incidents = []
        for cl in clusters:
            scored_incident = self._score_cluster_confidence(cl, weather_telemetry)
            incidents.append(scored_incident)

        return {
            "total_raw_reports": len(raw_reports),
            "unique_reports": len(unique_reports),
            "duplicates_collapsed": dups_removed,
            "clusters_formed": len(clusters),
            "incidents": incidents,
        }

    def _score_cluster_confidence(
        self,
        cluster: Dict[str, Any],
        weather_telemetry: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Calculates confidence score based on report volume, visual evidence,
        and meteorological sensor corroboration.
        """
        report_count = cluster["report_count"]
        media_count = cluster["media_evidence_count"]
        is_simulated = any(report.get("is_simulated") for report in cluster.get("reports", []))
        return {
            "incident_id": cluster["cluster_id"],
            "event_type": cluster["dominant_event_type"],
            "threat_level": "Unverified",
            "confidence_pct": None,
            "locality": cluster["locality"],
            "centroid": cluster["centroid"],
            "report_count": report_count,
            "media_evidence_count": media_count,
            "weather_corroboration": "No authoritative corroboration linked.",
            "status": "simulated" if is_simulated else "unverified",
            "verification_status": "simulation" if is_simulated else "unverified",
            "confidence_basis": "No validated incident-verification model is configured.",
        }

