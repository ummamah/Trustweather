"""Mocked authentication and persistence workflows for citizen reports."""
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from trustweather.api import routes_reports
from trustweather.api.routes_reports import ModerationUpdate, ReportSubmission
from trustweather.persistence.supabase_reports import SupabaseUnavailableError


def test_submission_requires_bearer_token():
    with pytest.raises(HTTPException) as error:
        routes_reports.submit_report(
            ReportSubmission(
                event_type="flood",
                description="Water is rising on the road near the bridge.",
                locality="Madhapur",
            ),
            authorization=None,
        )
    assert error.value.status_code == 401


def test_submit_and_retrieve_reports_use_authenticated_user(monkeypatch):
    seen = {}
    monkeypatch.setattr(routes_reports.store, "authenticate", lambda token: {"id": "user-1"})

    def save(token, user_id, payload):
        seen.update({"token": token, "user_id": user_id, "payload": payload})
        return {"id": "report-1", **payload}

    monkeypatch.setattr(routes_reports.store, "submit_report", save)
    submitted = routes_reports.submit_report(
        ReportSubmission(
            event_type="flood",
            description="Water is rising near the bridge.",
            locality="Madhapur",
        ),
        authorization="Bearer caller-jwt",
    )
    assert submitted["id"] == "report-1"
    assert seen["user_id"] == "user-1"
    assert "reporter_id" not in seen["payload"]

    monkeypatch.setattr(
        routes_reports.store,
        "list_reports",
        lambda token, user_id: [{"reporter_id": user_id}],
    )
    retrieved = routes_reports.list_my_reports("Bearer caller-jwt")
    assert retrieved[0]["reporter_id"] == "user-1"
    assert retrieved[0]["source"] == "Authenticated citizen submission"
    assert retrieved[0]["verification_status"] == "unverified"
    assert retrieved[0]["source_url"] is None


def test_report_history_is_authenticated_and_returns_prior_statuses(monkeypatch):
    monkeypatch.setattr(routes_reports.store, "authenticate", lambda token: {"id": "user-1"})
    monkeypatch.setattr(
        routes_reports.store,
        "report_history",
        lambda token, report_id: [{"report_id": report_id, "verification_status": "unverified"}],
    )
    assert routes_reports.get_report_history(
        "report-1", authorization="Bearer caller-jwt"
    ) == [{"report_id": "report-1", "verification_status": "unverified"}]


def test_report_validation_rejects_bad_coordinates_and_unsupported_types():
    with pytest.raises(ValueError):
        ReportSubmission(
            event_type="flood",
            description="Water is rising near the bridge.",
            locality="Madhapur",
            latitude=17.4,
        )
    with pytest.raises(ValueError):
        ReportSubmission(
            event_type="unknown",
            description="A sufficiently long report description.",
            locality="Madhapur",
        )


def test_moderation_requires_admin_role_and_cited_current_source(monkeypatch):
    timestamp = datetime.now(timezone.utc).isoformat()
    update = ModerationUpdate(
        verification_status="verified",
        moderation_note="Cross-checked against current IMD bulletin.",
        verification_source_url="https://mausam.imd.gov.in/warnings",
        verification_source_timestamp=timestamp,
    )
    monkeypatch.setattr(
        routes_reports.store,
        "authenticate",
        lambda token: {"id": "user-2", "app_metadata": {"role": "reporter"}},
    )
    with pytest.raises(HTTPException) as error:
        routes_reports.moderate_report("report-1", update, "Bearer reporter-jwt")
    assert error.value.status_code == 403

    monkeypatch.setattr(
        routes_reports.store,
        "authenticate",
        lambda token: {"id": "admin-1", "app_metadata": {"role": "admin"}},
    )
    with pytest.raises(HTTPException) as error:
        routes_reports.moderate_report(
            "report-1",
            ModerationUpdate(
                verification_status="verified",
                moderation_note="Uncited source.",
            ),
            "Bearer admin-jwt",
        )
    assert error.value.status_code == 422


def test_admin_moderation_persists_current_official_citation(monkeypatch):
    monkeypatch.setattr(
        routes_reports.store,
        "authenticate",
        lambda token: {"id": "admin-1", "app_metadata": {"role": "admin"}},
    )
    saved = {}

    def moderate(token, report_id, update):
        saved.update({"report_id": report_id, **update})
        return saved

    monkeypatch.setattr(routes_reports.store, "moderate_report", moderate)
    result = routes_reports.moderate_report(
        "report-1",
        ModerationUpdate(
            verification_status="verified",
            moderation_note="Checked by a moderator.",
            verification_source_url="https://mausam.imd.gov.in/warnings",
            verification_source_timestamp=datetime.now(timezone.utc),
        ),
        "Bearer admin-jwt",
    )
    assert result["verification_status"] == "verified"
    assert result["verification_source_url"].startswith("https://")
    assert result["verification_source_timestamp"]


def test_persistence_disabled_is_reported_as_unavailable(monkeypatch):
    monkeypatch.setattr(
        routes_reports.store,
        "authenticate",
        lambda token: (_ for _ in ()).throw(SupabaseUnavailableError("missing configuration")),
    )
    with pytest.raises(HTTPException) as error:
        routes_reports.list_my_reports("Bearer user-jwt")
    assert error.value.status_code == 503
