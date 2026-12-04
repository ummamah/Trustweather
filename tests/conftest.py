"""
Pytest configuration and fixtures for TrustWeather AI tests.

Patches:
- xxhash / langsmith DLLs (blocked by Application Control policy in this environment)
- requests.get: immediately raises ConnectionError in test environment so all connectors
  fall through to their offline fallbacks without waiting for a network timeout.
"""
import sys
import types

# ---------------------------------------------------------------------------
# 1. Patch blocked DLL modules BEFORE pytest loads any plugins
# ---------------------------------------------------------------------------
def _make_mock_module(name: str) -> types.ModuleType:
    mod = types.ModuleType(name)
    return mod

for _blocked in ("xxhash", "langsmith", "langsmith.pytest_plugin"):
    if _blocked not in sys.modules:
        sys.modules[_blocked] = _make_mock_module(_blocked)

# ---------------------------------------------------------------------------
# 2. Patch requests.get to raise ConnectionError immediately in tests
#    so sandbox network-blocked calls fall through to offline fallbacks.
# ---------------------------------------------------------------------------
import requests as _requests
import requests.exceptions as _req_exc

_original_requests_get = _requests.get

def _offline_requests_get(url, **kwargs):
    """Simulate no-network environment: immediately raise ConnectionError."""
    raise _req_exc.ConnectionError(
        f"[TrustWeather Test Sandbox] Network blocked — offline fallback active. URL: {url}"
    )

_requests.get = _offline_requests_get

# ---------------------------------------------------------------------------
# 3. Speed up connector retry loops during tests
# ---------------------------------------------------------------------------
import time as _time
_original_sleep = _time.sleep

def _fast_sleep(seconds):
    """Skip sleep in tests (connector retry backoff would waste minutes)."""
    pass  # No-op: skip backoff waits entirely in test environment

_time.sleep = _fast_sleep

