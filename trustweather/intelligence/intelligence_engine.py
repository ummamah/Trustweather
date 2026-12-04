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
            item["coordinates"] = {"latitude": geo_res["latitude"], "longitude": geo_res["longitude"]}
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

        # 1. Volume Score (asymptote towards 1.0; 30+ reports -> ~0.95)
        volume_score = min(1.0, 0.40 + 0.02 * report_count)

        # 2. Visual Confirmation Score
        visual_score = 0.95 if media_count >= 5 else (0.75 if media_count > 0 else 0.50)

        # 3. Meteorological Sensor Corroboration
        precip = 0.0
        if weather_telemetry:
            precip = float(weather_telemetry.get("current", {}).get("precipitation_mm", 0.0))
        
        if precip >= 75.0:  # Heavy rainfall confirms inundation
            weather_score = 0.98
            weather_desc = f"Strong meteorological corroboration: extreme precipitation ({precip:.1f} mm/hr) recorded."
        elif precip >= 25.0:
            weather_score = 0.80
            weather_desc = f"Moderate meteorological agreement: rainfall ({precip:.1f} mm/hr) recorded."
        else:
            weather_score = 0.45
            weather_desc = "Low meteorological agreement: clear or minimal precipitation recorded."

        # Composite ground truth confidence
        confidence = 0.45 * volume_score + 0.30 * weather_score + 0.25 * visual_score
        confidence_pct = round(confidence * 100.0, 1)

        # Threat Level
        if confidence_pct >= 90.0 and (report_count >= 20 or precip >= 75.0):
            threat_level = "Critical"
        elif confidence_pct >= 75.0:
            threat_level = "High"
        elif confidence_pct >= 50.0:
            threat_level = "Medium"
        else:
            threat_level = "Low"

        return {
            "incident_id": cluster["cluster_id"],
            "event_type": cluster["dominant_event_type"],
            "threat_level": threat_level,
            "confidence_pct": confidence_pct,
            "locality": cluster["locality"],
            "centroid": cluster["centroid"],
            "report_count": report_count,
            "media_evidence_count": media_count,
            "weather_corroboration": weather_desc,
            "status": "ACTIVE_VERIFIED",
        }

