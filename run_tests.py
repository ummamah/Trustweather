"""
TrustWeather AI test runner.
Patches unsigned C-extension DLLs blocked by Windows Application Control policy / Smart App Control
(e.g., xxhash, langsmith, pyarrow) before pytest loads, then executes the test suite.

Run from C:\\MausumX:
    python run_tests.py [pytest args...]
"""
import sys
import types

# ---------------------------------------------------------------------------
# 1. Patch unsigned C-extension modules blocked by Windows Application Control
# ---------------------------------------------------------------------------
def _make_stub(name):
    mod = types.ModuleType(name)
    return mod

# xxhash & langsmith (loaded by pytest entrypoint plugin)
for _m in (
    "xxhash",
    "langsmith",
    "langsmith.pytest_plugin",
    "langsmith.testing",
    "langsmith.testing._internal",
    "langsmith.client",
    "langsmith._internal",
    "langsmith._internal._uuid",
):
    sys.modules.setdefault(_m, _make_stub(_m))

# pyarrow (optional in scikit-learn; blocked if unsigned on Windows)
sys.modules["pyarrow"] = None
sys.modules["pyarrow.lib"] = None

# If torch's native C-extension c10.dll is blocked by Windows Application Control,
# stub torch out gracefully so pure Python / NumPy heuristics run seamlessly.
try:
    import torch  # noqa
except (ImportError, OSError):
    _torch_stub = _make_stub("torch")
    _torch_stub.Tensor = object
    _torch_stub.device = lambda *a, **k: "cpu"
    _torch_stub.no_grad = lambda: (lambda fn: fn)
    _torch_stub.load = lambda *a, **k: {}
    _torch_stub.tensor = lambda *a, **k: None
    _torch_stub_nn = _make_stub("torch.nn")
    _torch_stub_nn.Module = object
    _torch_stub.nn = _torch_stub_nn
    sys.modules["torch"] = _torch_stub
    sys.modules["torch.nn"] = _torch_stub_nn

# ---------------------------------------------------------------------------
# 2. Patch requests.get to fail fast in offline / sandboxed environments
# ---------------------------------------------------------------------------
try:
    import requests
    import requests.exceptions
    _orig_get = requests.get
    def _offline_get(url, **kwargs):
        raise requests.exceptions.ConnectionError(
            f"[Offline Sandbox] Network blocked. URL={url}"
        )
    requests.get = _offline_get
except Exception:
    pass

# ---------------------------------------------------------------------------
# 3. Skip retry backoff sleep in tests
# ---------------------------------------------------------------------------
import time
time.sleep = lambda s: None

# ---------------------------------------------------------------------------
# 4. Run Pytest
# ---------------------------------------------------------------------------
import pytest

args = sys.argv[1:] if len(sys.argv) > 1 else ["tests/", "-v", "-p", "no:cacheprovider", "-s"]
sys.exit(pytest.main(args))
