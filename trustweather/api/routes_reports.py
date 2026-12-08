"""Authenticated citizen reports, report history, and moderation endpoints."""
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field, model_validator

from trustweather.persistence.supabase_reports import (
    SupabaseReportStore,
    SupabaseRequestError,
    SupabaseUnavailableError,
)

router = APIRouter(prefix="/reports", tags=["Citizen Reports"])
store = SupabaseReportStore()


class ReportSubmission(BaseModel):
    event_type: str = Field(min_length=1, max_length=32)
    description: str = Field(min_length=10, max_length=1000)
    locality: str = Field(min_length=1, max_length=120)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    observed_at: Optional[datetime] = None

    @model_validator(mode="after")
    def validate_report(self):
        allowed_types = {"flood", "cyclone", "storm", "landslide", "fire", "earthquake", "other"}
        if self.event_type not in allowed_types:
            raise ValueError("Unsupported report event type.")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Latitude and longitude must be supplied together.")
        self.description = self.description.strip()
        self.locality = self.locality.strip()
        return self


class ModerationUpdate(BaseModel):
    verification_status: str
    moderation_note: str = Field(min_length=1, max_length=1000)
    verification_source_url: Optional[str] = None
    verification_source_timestamp: Optional[datetime] = None


def _access_token(authorization: Optional[str]) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="A Supabase user access token is required.")
    token = authorization[7:].strip()
    if not token or len(token) > 8192:
        raise HTTPException(status_code=401, detail="The Supabase access token is invalid.")
    return token


def _authenticated_user(access_token: str):
    try:
        return store.authenticate(access_token)
    except SupabaseUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except SupabaseRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _map_store_errors(callback):
    try:
        return callback()
    except SupabaseUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except SupabaseRequestError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _public_report_item(report):
    observed_at = report.get("observed_at")
    stale = False
    if observed_at:
        try:
            observed = datetime.fromisoformat(str(observed_at).replace("Z", "+00:00"))
            if observed.tzinfo is None:
                observed = observed.replace(tzinfo=timezone.utc)
            stale = observed < datetime.now(timezone.utc) - timedelta(hours=24)
        except ValueError:
            stale = True
    return {
        **report,
        "source": "Authenticated citizen submission",
        "source_url": None,
        "evidence_type": "citizen_submission",
        "location": {
            "name": report.get("locality"),
            "latitude": report.get("latitude"),
            "longitude": report.get("longitude"),
        },
        "published_at": None,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "status": "stored_stale" if stale else "stored",
        "availability": "stale" if stale else "stored",
        "is_stale": stale,
        "is_simulated": False,
        "verification_status": report.get("verification_status", "unverified"),
    }


@router.get("")
def list_my_reports(authorization: Optional[str] = Header(default=None)):
    token = _access_token(authorization)
    user = _authenticated_user(token)
    reports = _map_store_errors(lambda: store.list_reports(token, user["id"]))
    return [_public_report_item(report) for report in reports]


@router.get("/admin")
def list_reports_for_moderation(authorization: Optional[str] = Header(default=None)):
    token = _access_token(authorization)
    user = _authenticated_user(token)
    if (user.get("app_metadata") or {}).get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator authorization is required.")
    reports = _map_store_errors(lambda: store.list_reports(token))
    return [_public_report_item(report) for report in reports]


@router.post("", status_code=201)
def submit_report(
    payload: ReportSubmission,
    authorization: Optional[str] = Header(default=None),
):
    token = _access_token(authorization)
    user = _authenticated_user(token)
    report = payload.model_dump(exclude_none=True)
    if "observed_at" in report:
        report["observed_at"] = report["observed_at"].isoformat()
    saved_report = _map_store_errors(lambda: store.submit_report(token, user["id"], report))
    return _public_report_item(saved_report)


@router.get("/{report_id}/history")
def get_report_history(
    report_id: str,
    authorization: Optional[str] = Header(default=None),
):
    token = _access_token(authorization)
    _authenticated_user(token)
    return _map_store_errors(lambda: store.report_history(token, report_id))


@router.patch("/{report_id}/moderation")
def moderate_report(
    report_id: str,
    payload: ModerationUpdate,
    authorization: Optional[str] = Header(default=None),
):
    token = _access_token(authorization)
    user = _authenticated_user(token)
    app_metadata = user.get("app_metadata") or {}
    if app_metadata.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator authorization is required.")
    if payload.verification_status not in {"pending_review", "verified", "rejected"}:
        raise HTTPException(status_code=422, detail="Unsupported moderation status.")
    update = payload.model_dump(exclude_none=True)
    if payload.verification_status == "verified":
        source_url = payload.verification_source_url
        source_time = payload.verification_source_timestamp
        parsed_url = urlparse(source_url or "")
        if (
            parsed_url.scheme != "https"
            or not parsed_url.hostname
            or not (parsed_url.hostname == "gov.in" or parsed_url.hostname.endswith(".gov.in"))
            or source_time is None
        ):
            raise HTTPException(
                status_code=422,
                detail="Verification requires an HTTPS government source URL and its timestamp.",
            )
        current_time = datetime.now(timezone.utc)
        if source_time.tzinfo is None:
            source_time = source_time.replace(tzinfo=timezone.utc)
        if source_time > current_time + timedelta(minutes=5) or source_time < current_time - timedelta(hours=24):
            raise HTTPException(
                status_code=422,
                detail="The cited government source timestamp must be current (within 24 hours).",
            )
        update["verification_source_timestamp"] = source_time.isoformat()
    else:
        update.pop("verification_source_url", None)
        update.pop("verification_source_timestamp", None)
    return _map_store_errors(lambda: store.moderate_report(token, report_id, update))
