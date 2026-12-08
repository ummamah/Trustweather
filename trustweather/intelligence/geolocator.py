"""Hyderabad Locality Gazetteer and Geolocation Resolver."""
import json
import re
from pathlib import Path
from typing import Dict, Any, Optional, Tuple
from PIL import Image, ExifTags
from trustweather.config import settings

class HyderabadGeolocator:
    """Resolves locality names to latitude/longitude and extracts image EXIF GPS."""

    def __init__(self, gazetteer_path: Optional[Path] = None):
        self.gazetteer_path = gazetteer_path or settings.GAZETTEER_PATH
        self.gazetteer = self._load_gazetteer()

    def _load_gazetteer(self) -> Dict[str, Any]:
        if not self.gazetteer_path.exists():
            return {
                "city": "Hyderabad",
                "default_coordinates": {"latitude": 17.3850, "longitude": 78.4867},
                "localities": {},
            }
        try:
            with open(self.gazetteer_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"city": "Hyderabad", "default_coordinates": {"latitude": 17.3850, "longitude": 78.4867}, "localities": {}}

    def extract_from_text(self, text: str) -> Optional[Dict[str, Any]]:
        """
        Scans text for Hyderabad locality aliases and returns geographic coordinate metadata.
        """
        text_lower = text.lower()
        localities = self.gazetteer.get("localities", {})

        for loc_key, loc_info in localities.items():
            # Check primary name
            if re.search(r"\b" + re.escape(loc_key) + r"\b", text_lower):
                return {
                    "matched_locality": loc_info["name"],
                    "latitude": loc_info["latitude"],
                    "longitude": loc_info["longitude"],
                    "zone": loc_info["zone"],
                    "flood_risk": loc_info["flood_risk"],
                    "source": "text_gazetteer_match",
                }
            # Check aliases
            for alias in loc_info.get("aliases", []):
                if re.search(r"\b" + re.escape(alias.lower()) + r"\b", text_lower):
                    return {
                        "matched_locality": loc_info["name"],
                        "latitude": loc_info["latitude"],
                        "longitude": loc_info["longitude"],
                        "zone": loc_info["zone"],
                        "flood_risk": loc_info["flood_risk"],
                        "source": "text_alias_match",
                    }

        return None

    def extract_from_exif(self, image_path: Path) -> Optional[Dict[str, float]]:
        """Extracts latitude and longitude from image EXIF metadata if present."""
        if not image_path.exists():
            return None
        try:
            with Image.open(image_path) as img:
                exif = img.getexif()
                if not exif:
                    return None
                gps_info = exif.get_ifd(ExifTags.IFD.GPSInfo)
                if not gps_info:
                    return None

                def decimal_degrees(values, reference):
                    if not isinstance(values, (tuple, list)) or len(values) != 3:
                        return None
                    parts = []
                    for value in values:
                        numerator = float(value.numerator) if hasattr(value, "numerator") else float(value[0]) / float(value[1])
                        parts.append(numerator)
                    result = parts[0] + parts[1] / 60.0 + parts[2] / 3600.0
                    if reference in ("S", "W"):
                        result = -result
                    return result

                lat = decimal_degrees(gps_info.get(2), gps_info.get(1))
                lon = decimal_degrees(gps_info.get(4), gps_info.get(3))
                if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    return None
                return {"latitude": lat, "longitude": lon}
        except (OSError, ValueError, TypeError, ZeroDivisionError, AttributeError):
            return None
        return None

    def resolve_location(
        self,
        text: Optional[str] = None,
        provided_coords: Optional[Dict[str, float]] = None,
        image_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Hierarchical georesolution: Provided GPS -> EXIF GPS -> Text Gazetteer -> City Default."""
        # 1. Provided GPS coordinates
        if provided_coords and "latitude" in provided_coords and "longitude" in provided_coords:
            try:
                lat = float(provided_coords["latitude"])
                lon = float(provided_coords["longitude"])
            except (TypeError, ValueError):
                lat, lon = None, None
            if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                provided_coords = None
            else:
                nearest = self._find_nearest_locality(lat, lon)
                return {
                    "latitude": lat,
                    "longitude": lon,
                    "locality": nearest.get("name") if nearest else "Location provided",
                    "flood_risk": nearest.get("flood_risk") if nearest else "unknown",
                    "resolution_method": "direct_gps",
                }

        # 2. EXIF GPS
        if image_path:
            exif_gps = self.extract_from_exif(image_path)
            if exif_gps:
                nearest = self._find_nearest_locality(exif_gps["latitude"], exif_gps["longitude"])
                return {
                    "latitude": exif_gps["latitude"],
                    "longitude": exif_gps["longitude"],
                    "locality": nearest.get("name") if nearest else "Hyderabad Urban Area",
                    "flood_risk": nearest.get("flood_risk") if nearest else "medium",
                    "resolution_method": "exif_gps",
                }

        # 3. Text Gazetteer match
        if text:
            text_match = self.extract_from_text(text)
            if text_match:
                return {
                    "latitude": text_match["latitude"],
                    "longitude": text_match["longitude"],
                    "locality": text_match["matched_locality"],
                    "flood_risk": text_match["flood_risk"],
                    "resolution_method": "gazetteer_ner",
                }

        # Missing location evidence remains missing; never place it at the city centroid.
        return {
            "latitude": None,
            "longitude": None,
            "locality": "Location unavailable",
            "flood_risk": "unknown",
            "resolution_method": "unresolved",
        }

    def _find_nearest_locality(self, lat: float, lon: float) -> Optional[Dict[str, Any]]:
        best_dist = float("inf")
        best_loc = None
        for loc in self.gazetteer.get("localities", {}).values():
            d = (loc["latitude"] - lat) ** 2 + (loc["longitude"] - lon) ** 2
            if d < best_dist:
                best_dist = d
                best_loc = loc
        return best_loc

