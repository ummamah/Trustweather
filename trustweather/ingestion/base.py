"""Shared HTTP, cache, and provenance behavior for source connectors."""
import json
import logging
import hashlib
import time
from datetime import datetime, timezone, timedelta
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import requests

from trustweather.config import settings

logger = logging.getLogger(__name__)


def item_freshness(timestamp: Any, max_age_seconds: int) -> str:
    """Classify a source timestamp without substituting retrieval time."""
    if not isinstance(timestamp, str) or not timestamp.strip():
        return "unknown"
    try:
        parsed = datetime.fromisoformat(timestamp.strip().replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return "unknown"
    age = datetime.now(timezone.utc) - parsed.astimezone(timezone.utc)
    if age < timedelta(minutes=-5):
        return "unknown"
    return "stale" if age.total_seconds() > max_age_seconds else "fresh"


class BaseConnector(ABC):
    """Abstract base class for bounded, traceable source connectors."""

    def __init__(self, name: str, cache_ttl: int = settings.CACHE_TTL_SECONDS):
        self.name = name
        self.cache_ttl = cache_ttl
        self.cache_dir = settings.CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.last_error: Optional[str] = None

    def _get_cache_path(self, cache_key: str) -> Path:
        hashed = hashlib.sha256(cache_key.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{self.name}_{hashed}.json"

    def read_cache(self, cache_key: str) -> Optional[Tuple[Dict[str, Any], float]]:
        cache_file = self._get_cache_path(cache_key)
        if not cache_file.exists():
            return None
        try:
            with cache_file.open("r", encoding="utf-8") as cache_file_handle:
                cached = json.load(cache_file_handle)
            payload = cached.get("payload")
            cached_at = float(cached.get("_cached_at", 0))
            if isinstance(payload, dict) and cached_at > 0:
                return payload, cached_at
            logger.warning("Ignoring malformed %s cache entry", self.name)
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("Could not read %s cache: %s", self.name, exc)
        return None

    def cache_result(
        self,
        payload: Dict[str, Any],
        cached_at: float,
        *,
        failed: bool = False,
    ) -> Dict[str, Any]:
        """Return cached data with truthful age and availability metadata."""
        result = dict(payload)
        age = max(0, int(time.time() - cached_at))
        is_simulated = bool(result.get("is_simulated"))
        is_stale = age >= self.cache_ttl or bool(result.get("is_stale"))
        result.setdefault("source_retrieved_at", result.get("retrieved_at"))
        retrieved_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        result.update({
            "retrieved_at": retrieved_at,
            "cache_age_seconds": age,
            "is_stale": is_stale,
            "last_error": self.last_error if failed else None,
        })
        if is_simulated:
            result.update({"status": "simulated", "availability": "simulated"})
        else:
            result.update({
                "status": "stale" if is_stale else "cached",
                "availability": "stale" if is_stale else "cached",
            })
        for collection_key in ("events", "reports", "alerts"):
            collection = result.get(collection_key)
            if not isinstance(collection, list):
                continue
            updated_items = []
            for item in collection:
                if not isinstance(item, dict):
                    continue
                normalized_item = dict(item)
                normalized_item.setdefault("source_retrieved_at", item.get("retrieved_at"))
                normalized_item["retrieved_at"] = retrieved_at
                if not normalized_item.get("is_simulated"):
                    item_is_stale = is_stale or bool(normalized_item.get("is_stale"))
                    normalized_item["status"] = "stale" if item_is_stale else result["status"]
                    normalized_item["availability"] = "stale" if item_is_stale else result["availability"]
                    normalized_item["is_stale"] = item_is_stale
                    if item_is_stale:
                        normalized_item["freshness"] = "stale"
                updated_items.append(normalized_item)
            result[collection_key] = updated_items
        return result

    def save_to_cache(self, cache_key: str, payload: Dict[str, Any]) -> None:
        cache_file = self._get_cache_path(cache_key)
        try:
            with cache_file.open("w", encoding="utf-8") as cache_file_handle:
                json.dump({"_cached_at": time.time(), "payload": payload}, cache_file_handle)
        except (OSError, TypeError, ValueError) as exc:
            logger.warning("Could not write %s cache: %s", self.name, exc)

    def execute_http_get(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: int = settings.REQUEST_TIMEOUT_SECONDS,
        max_retries: int = settings.MAX_RETRY_ATTEMPTS,
        headers: Optional[Dict[str, str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """GET JSON with bounded retries and explicit failure logging."""
        self.last_error = None
        for attempt in range(max(1, max_retries)):
            try:
                response = requests.get(url, params=params, headers=headers, timeout=timeout)
                if response.status_code == 429 or response.status_code >= 500:
                    retry_after = response.headers.get("Retry-After")
                    try:
                        delay = min(3.0, max(0.0, float(retry_after))) if retry_after else min(2.0 ** attempt, 3.0)
                    except (TypeError, ValueError):
                        delay = min(2.0 ** attempt, 3.0)
                    self.last_error = f"HTTP {response.status_code}"
                    if attempt + 1 < max_retries:
                        time.sleep(delay)
                        continue
                    logger.warning(
                        "Source request exhausted retries",
                        extra={"source": self.name, "status_code": response.status_code},
                    )
                    return None
                if response.status_code >= 400:
                    self.last_error = f"HTTP {response.status_code}"
                    logger.warning(
                        "Source rejected request",
                        extra={"source": self.name, "status_code": response.status_code},
                    )
                    return None
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise ValueError("Source returned a non-object JSON payload")
                return data
            except (requests.RequestException, ValueError, TypeError) as exc:
                self.last_error = type(exc).__name__
                logger.warning(
                    "Source request failed",
                    extra={
                        "source": self.name,
                        "attempt": attempt + 1,
                        "error_type": type(exc).__name__,
                    },
                )
                if attempt + 1 < max_retries:
                    time.sleep(min(2.0 ** attempt, 3.0))
        return None

    def unavailable(self, source_name: str, source_url: str, evidence_type: str) -> Dict[str, Any]:
        """Build a no-data response without a success-shaped fallback."""
        return {
            "source": source_name,
            "source_url": source_url,
            "evidence_type": evidence_type,
            "status": "unavailable",
            "availability": "unavailable",
            "is_simulated": False,
            "is_stale": False,
            "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "error": self.last_error or "No live response or cached source data is available.",
        }

    @abstractmethod
    def fetch(self, **kwargs) -> Dict[str, Any]:
        """Fetch and normalize data from the source."""
