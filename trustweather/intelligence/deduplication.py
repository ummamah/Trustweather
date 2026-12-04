"""Text and Image Deduplication Engine for disaster feeds."""
import re
from pathlib import Path
from typing import Dict, Any, List, Set, Tuple, Optional
import imagehash
from PIL import Image

class DeduplicationEngine:
    """Detects viral copy-pasted crisis text and recycled disaster imagery."""

    @staticmethod
    def get_text_shingles(text: str, k: int = 3) -> Set[str]:
        """Extracts character or word shingles for MinHash / Jaccard calculation."""
        tokens = re.findall(r"\w+", text.lower())
        if len(tokens) < k:
            return set(tokens)
        return {" ".join(tokens[i:i+k]) for i in range(len(tokens) - k + 1)}

    @classmethod
    def text_similarity(cls, text1: str, text2: str) -> float:
        """Calculates Jaccard similarity between two text snippets."""
        s1 = cls.get_text_shingles(text1)
        s2 = cls.get_text_shingles(text2)
        if not s1 or not s2:
            return 0.0
        intersection = len(s1.intersection(s2))
        union = len(s1.union(s2))
        return float(intersection) / float(union) if union > 0 else 0.0

    @staticmethod
    def image_perceptual_hash(image_path: Path) -> Optional[str]:
        """Calculates average perceptual hash (aHash) of image."""
        if not image_path.exists():
            return None
        try:
            with Image.open(image_path) as img:
                return str(imagehash.average_hash(img))
        except Exception:
            return None

    @classmethod
    def are_images_near_duplicates(
        cls,
        image_path1: Path,
        image_path2: Path,
        hamming_threshold: int = 6
    ) -> bool:
        """Compares two images using perceptual hash distance."""
        h1 = cls.image_perceptual_hash(image_path1)
        h2 = cls.image_perceptual_hash(image_path2)
        if not h1 or not h2:
            return False
        dist = imagehash.hex_to_hash(h1) - imagehash.hex_to_hash(h2)
        return dist <= hamming_threshold

    @classmethod
    def deduplicate_reports(
        cls,
        reports: List[Dict[str, Any]],
        text_threshold: float = 0.65
    ) -> Tuple[List[Dict[str, Any]], int]:
        """
        Groups near-duplicate citizen posts and increments duplicate counts.
        Returns:
            (unique_reports, total_duplicates_collapsed)
        """
        unique: List[Dict[str, Any]] = []
        dup_count = 0

        for r in reports:
            text = r.get("text", "")
            is_dup = False
            for u in unique:
                u_text = u.get("text", "")
                sim = cls.text_similarity(text, u_text)
                if sim >= text_threshold:
                    u["duplicate_count"] = u.get("duplicate_count", 1) + 1
                    u.setdefault("duplicate_sources", []).append(r.get("username") or r.get("report_id"))
                    is_dup = True
                    dup_count += 1
                    break
            if not is_dup:
                r_copy = dict(r)
                r_copy["duplicate_count"] = 1
                unique.append(r_copy)

        return unique, dup_count

