"""Supabase REST adapter tests with mocked upstream calls."""
from trustweather.config import settings
from trustweather.persistence.supabase_reports import SupabaseReportStore


class MockResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.content = b"[]" if payload is not None else b""

    def json(self):
        return self._payload


def test_supabase_uses_user_jwt_and_anon_key_only(monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_ANON_KEY", "public-anon-key")
    calls = []

    def fake_get(url, headers, timeout):
        calls.append(("auth", url, headers, timeout))
        return MockResponse(200, {"id": "user-1", "app_metadata": {}})

    def fake_request(method, url, headers, params, json, timeout):
        calls.append((method, url, headers, params, json, timeout))
        return MockResponse(201, [{"id": "report-1", "reporter_id": "user-1"}])

    monkeypatch.setattr("trustweather.persistence.supabase_reports.requests.get", fake_get)
    monkeypatch.setattr("trustweather.persistence.supabase_reports.requests.request", fake_request)
    store = SupabaseReportStore()

    user = store.authenticate("caller-user-jwt")
    result = store.submit_report(
        "caller-user-jwt",
        user["id"],
        {"event_type": "flood", "description": "Water across a local road.", "locality": "Madhapur"},
    )

    assert result["reporter_id"] == "user-1"
    assert calls[0][2]["Authorization"] == "Bearer caller-user-jwt"
    assert calls[1][2]["Authorization"] == "Bearer caller-user-jwt"
    assert calls[1][2]["apikey"] == "public-anon-key"
    assert all("service_role" not in str(call) for call in calls)
    assert calls[1][4]["reporter_id"] == "user-1"
