"""Helpers for safely displaying untrusted source data in the dashboard."""
import html
from urllib.parse import urlparse
from typing import Optional


def escape_html(value: object) -> str:
    return html.escape(str(value), quote=True)


def safe_https_url(value: object) -> Optional[str]:
    if not isinstance(value, str):
        return None
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        return None
    return value
