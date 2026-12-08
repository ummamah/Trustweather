"""Dashboard helpers prevent unsafe links and HTML rendering of feed text."""
from trustweather.dashboard.safe_render import escape_html, safe_https_url


def test_untrusted_feed_text_is_escaped_before_html_rendering():
    assert escape_html('<img src=x onerror="alert(1)">') == (
        "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;"
    )


def test_source_links_require_plain_https_urls():
    assert safe_https_url("https://reliefweb.int/report/example")
    assert safe_https_url("javascript:alert(1)") is None
    assert safe_https_url("https://user:pass@example.org/") is None
    assert safe_https_url(None) is None
