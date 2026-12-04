"""TrustWeather AI Platform package."""
import sys

# Automatically intercept unsigned C-extensions blocked by Windows Application Control / Smart App Control
if "pyarrow" not in sys.modules:
    sys.modules["pyarrow"] = None
    sys.modules["pyarrow.lib"] = None

__version__ = "1.0.0"

