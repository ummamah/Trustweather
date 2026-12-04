"""Spatiotemporal DBSCAN clustering with Haversine distance metric."""
import math
from typing import Dict, Any, List, Optional
import numpy as np
from sklearn.cluster import DBSCAN

EARTH_RADIUS_KM = 6371.0088

class SpatiotemporalClusterer:
    """Clusters geolocated citizen and sensor reports into coherent physical incident clusters."""

    def __init__(self, eps_km: float = 4.0, min_samples: int = 3):
        self.eps_km = eps_km
        self.min_samples = min_samples
        # Convert eps from km to radians for Haversine
        self.eps_radians = eps_km / EARTH_RADIUS_KM

    def cluster_reports(self, reports: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Runs DBSCAN clustering on reports containing latitude/longitude coordinates.
        Returns:
            List of formed incident clusters with metadata, report counts, and centroid coordinates.
        """
        valid_reports = []
        coords_rad = []

        for r in reports:
            coords = r.get("coordinates")
            if coords and "latitude" in coords and "longitude" in coords:
                lat = float(coords["latitude"])
                lon = float(coords["longitude"])
                valid_reports.append(r)
                # sklearn Haversine expects [lat_radians, lon_radians]
                coords_rad.append([math.radians(lat), math.radians(lon)])

        if len(valid_reports) < self.min_samples:
            return []

        coords_arr = np.array(coords_rad)
        db = DBSCAN(eps=self.eps_radians, min_samples=self.min_samples, metric="haversine")
        labels = db.fit_predict(coords_arr)

        clusters = []
        unique_labels = set(labels)

        for cid in unique_labels:
            if cid == -1:
                # Noise points
                continue

            indices = np.where(labels == cid)[0]
            cluster_reports = [valid_reports[i] for i in indices]
            
            # Centroid in degrees
            mean_lat = float(np.mean([r["coordinates"]["latitude"] for r in cluster_reports]))
            mean_lon = float(np.mean([r["coordinates"]["longitude"] for r in cluster_reports]))
            
            # Aggregate total report count including collapsed duplicate feeds
            total_reports = sum(r.get("duplicate_count", 1) for r in cluster_reports)

            # Count events by type
            event_types: Dict[str, int] = {}
            for r in cluster_reports:
                ev = r.get("event_type", "unknown")
                weight = r.get("duplicate_count", 1)
                event_types[ev] = event_types.get(ev, 0) + weight
            
            dominant_event = max(event_types.items(), key=lambda x: x[1])[0]

            # Collect media
            media_items = [r["media_ref"] for r in cluster_reports if r.get("has_media") and r.get("media_ref")]

            clusters.append({
                "cluster_id": f"INCIDENT_CLUSTER_{cid:03d}",
                "report_count": total_reports,
                "unique_report_count": len(cluster_reports),
                "dominant_event_type": dominant_event,
                "event_type_breakdown": event_types,
                "centroid": {"latitude": round(mean_lat, 5), "longitude": round(mean_lon, 5)},
                "locality": cluster_reports[0].get("locality", "Hyderabad Urban Area"),
                "reports": cluster_reports,
                "media_evidence_count": len(media_items),
                "media_refs": media_items,
            })

        return clusters
