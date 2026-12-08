"""Supabase Auth and PostgREST adapter using the caller's access token."""
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import requests

from trustweather.config import settings


class SupabaseUnavailableError(RuntimeError):
    """Raised when optional Supabase persistence is not configured."""


class SupabaseRequestError(RuntimeError):
    """Raised for upstream authentication or database failures."""


class SupabaseReportStore:
    """Use Supabase RLS with a verified user's JWT; never use service credentials."""

    def __init__(self):
        self.url = (settings.SUPABASE_URL or "").rstrip("/")
        self.anon_key = settings.SUPABASE_ANON_KEY

    def _require_config(self) -> None:
        if not self.url or not self.anon_key:
            raise SupabaseUnavailableError(
                "SUPABASE_URL and SUPABASE_ANON_KEY must be configured for report storage."
            )

    def _headers(self, access_token: str, *, content_type: bool = False) -> Dict[str, str]:
        headers = {
            "apikey": self.anon_key or "",
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }
        if content_type:
            headers["Content-Type"] = "application/json"
            headers["Prefer"] = "return=representation"
        return headers

    def authenticate(self, access_token: str) -> Dict[str, Any]:
        self._require_config()
        try:
            response = requests.get(
                f"{self.url}/auth/v1/user",
                headers=self._headers(access_token),
                timeout=settings.REQUEST_TIMEOUT_SECONDS,
            )
        except requests.RequestException as exc:
            raise SupabaseRequestError("Supabase authentication service is unavailable.") from exc
        if response.status_code in (401, 403):
            raise PermissionError("The Supabase access token is invalid or expired.")
        if response.status_code != 200:
            raise SupabaseRequestError(f"Supabase authentication failed with HTTP {response.status_code}.")
        try:
            user = response.json()
        except ValueError as exc:
            raise SupabaseRequestError("Supabase authentication returned invalid JSON.") from exc
        if not isinstance(user, dict) or not user.get("id"):
            raise SupabaseRequestError("Supabase authentication response did not contain a user ID.")
        return user

    def _request(
        self,
        method: str,
        path: str,
        access_token: str,
        *,
        params: Optional[Dict[str, str]] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Any:
        self._require_config()
        try:
            response = requests.request(
                method,
                f"{self.url}/rest/v1/{path}",
                headers=self._headers(access_token, content_type=payload is not None),
                params=params,
                json=payload,
                timeout=settings.REQUEST_TIMEOUT_SECONDS,
            )
        except requests.RequestException as exc:
            raise SupabaseRequestError("Supabase report storage is unavailable.") from exc
        if response.status_code in (401, 403):
            raise PermissionError("Supabase rejected this user's access to the report.")
        if response.status_code >= 400:
            raise SupabaseRequestError(
                f"Supabase report operation failed with HTTP {response.status_code}."
            )
        if not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise SupabaseRequestError("Supabase report storage returned invalid JSON.") from exc

    def list_reports(
        self, access_token: str, user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        params = {
            "select": "id,event_type,description,locality,latitude,longitude,observed_at,created_at,verification_status,moderation_note,verification_source_url,verification_source_timestamp",
            "order": "created_at.desc",
            "limit": "100",
        }
        if user_id:
            params["reporter_id"] = f"eq.{user_id}"
        result = self._request(
            "GET",
            "incident_reports",
            access_token,
            params=params,
        )
        return result if isinstance(result, list) else []

    def submit_report(
        self, access_token: str, user_id: str, report: Dict[str, Any]
    ) -> Dict[str, Any]:
        payload = dict(report)
        payload["reporter_id"] = user_id
        result = self._request(
            "POST",
            "incident_reports",
            access_token,
            payload=payload,
        )
        if not isinstance(result, list) or not result:
            raise SupabaseRequestError("Supabase did not return the saved report.")
        return result[0]

    def report_history(self, access_token: str, report_id: str) -> List[Dict[str, Any]]:
        encoded_id = quote(report_id, safe="")
        result = self._request(
            "GET",
            "incident_report_history",
            access_token,
            params={
                "select": "id,report_id,verification_status,note,source_url,source_timestamp,changed_at",
                "report_id": f"eq.{encoded_id}",
                "order": "changed_at.asc",
            },
        )
        return result if isinstance(result, list) else []

    def moderate_report(
        self,
        access_token: str,
        report_id: str,
        update: Dict[str, Any],
    ) -> Dict[str, Any]:
        encoded_id = quote(report_id, safe="")
        result = self._request(
            "PATCH",
            "incident_reports",
            access_token,
            params={"id": f"eq.{encoded_id}"},
            payload=update,
        )
        if not isinstance(result, list) or not result:
            raise SupabaseRequestError("No report was updated; it may not exist or be accessible.")
        return result[0]
