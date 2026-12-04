"""Base connector with TTL caching, retry logic, and fallback support."""
import json
import time
import hashlib
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, Optional
import requests
from trustweather.config import settings

class BaseConnector(ABC):
    """Abstract base class for all ingestion connectors."""

    def __init__(self, name: str, cache_ttl: int = settings.CACHE_TTL_SECONDS):
        self.name = name
        self.cache_ttl = cache_ttl
        self.cache_dir = settings.CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _get_cache_path(self, cache_key: str) -> Path:
        hashed = hashlib.sha256(cache_key.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{self.name}_{hashed}.json"

    def get_from_cache(self, cache_key: str) -> Optional[Dict[str, Any]]:
        """Retrieve cached payload if still valid under TTL."""
        cache_file = self._get_cache_path(cache_key)
        if not cache_file.exists():
            return None
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            cached_at = data.get("_cached_at", 0)
            if time.time() - cached_at < self.cache_ttl:
                return data.get("payload")
        except Exception:
            return None
        return None

    def save_to_cache(self, cache_key: str, payload: Dict[str, Any]) -> None:
        """Write payload to disk cache with current timestamp."""
        cache_file = self._get_cache_path(cache_key)
        try:
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump({"_cached_at": time.time(), "payload": payload}, f, indent=2)
        except Exception as e:
            # Cache write failure shouldn't crash the pipeline
            pass

    def execute_http_get(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: int = settings.REQUEST_TIMEOUT_SECONDS,
        max_retries: int = settings.MAX_RETRY_ATTEMPTS,
    ) -> Optional[Dict[str, Any]]:
        """HTTP GET with exponential backoff retry."""
        attempt = 0
        backoff = 1.0
        while attempt < max_retries:
            try:
                response = requests.get(url, params=params, timeout=timeout)
                if response.status_code == 200:
                    return response.json()
            except Exception:
                pass
            attempt += 1
            time.sleep(backoff)
            backoff *= 2.0
        return None

    @abstractmethod
    def fetch(self, **kwargs) -> Dict[str, Any]:
        """Fetch and normalize data from the source."""
        pass

