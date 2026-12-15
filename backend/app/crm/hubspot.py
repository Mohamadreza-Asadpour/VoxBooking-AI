"""HubSpot CRM provider (real HTTP integration, enabled only with a token).

The provider uses HubSpot's CRM v3 contacts API over httpx. With no
``VOXBOOKING_HUBSPOT_API_TOKEN`` configured it reports ``configured=False`` and
the sync service skips it honestly — the integration status endpoint reflects
this instead of pretending a connection exists.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.core.logging import get_logger, redact_mapping
from app.crm.base import CRMResult

logger = get_logger(__name__)

HUBSPOT_API_BASE = "https://api.hubapi.com"
DEFAULT_TIMEOUT = 10.0


class HubSpotCRMProvider:
    """Minimal but real HubSpot contact mirror."""

    name = "hubspot"
    configured = False

    def __init__(self, api_token: str | None) -> None:
        self.api_token = api_token
        self.configured = bool(api_token)

    # ------------------------------------------------------------------ util
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, *, json: dict[str, Any] | None = None) -> httpx.Response:
        response = httpx.request(
            method,
            f"{HUBSPOT_API_BASE}{path}",
            headers=self._headers(),
            json=json,
            timeout=DEFAULT_TIMEOUT,
        )
        if response.status_code >= 400:
            logger.warning(
                "hubspot request failed: %s %s -> %s",
                method,
                path,
                redact_mapping({"status": response.status_code, "body": response.text[:300]}),
            )
        return response

    # -------------------------------------------------------------- interface
    def health(self) -> CRMResult:
        if not self.configured:
            return CRMResult(
                ok=False,
                provider=self.name,
                skipped=True,
                error="VOXBOOKING_HUBSPOT_API_TOKEN is not configured",
            )
        try:
            response = self._request("GET", "/crm/v3/objects/contacts?limit=1")
            return CRMResult(
                ok=response.status_code == 200,
                provider=self.name,
                error=None if response.status_code == 200 else f"HTTP {response.status_code}",
            )
        except httpx.HTTPError as exc:
            return CRMResult(ok=False, provider=self.name, error=str(exc))

    def upsert_contact(
        self,
        *,
        customer_id: str,
        name: str,
        email: str | None,
        phone: str | None,
        properties: dict[str, Any] | None = None,
    ) -> CRMResult:
        if not self.configured:
            return CRMResult(ok=False, provider=self.name, skipped=True, error="hubspot not configured")
        props: dict[str, Any] = {
            "firstname": name.split(" ", 1)[0] or name,
            "lastname": name.split(" ", 1)[1] if " " in name else "",
            "phone": phone,
            "email": email,
        }
        props.update(properties or {})
        props = {key: value for key, value in props.items() if value}
        payload = {"properties": props}
        try:
            if email:
                # Idempotent upsert on email (HubSpot PATCH-by-idValue).
                response = self._request(
                    "PATCH",
                    f"/crm/v3/objects/contacts/idProperty=email/{email}",
                    json=payload,
                )
            else:
                response = self._request("POST", "/crm/v3/objects/contacts", json=payload)
            if response.status_code in (200, 201):
                external_id = response.json().get("id")
                return CRMResult(ok=True, provider=self.name, external_id=external_id)
            return CRMResult(ok=False, provider=self.name, error=f"HTTP {response.status_code}")
        except httpx.HTTPError as exc:
            return CRMResult(ok=False, provider=self.name, error=str(exc))

    def add_note(self, *, customer_id: str, body: str) -> CRMResult:
        """Engagement notes require a HubSpot contact id; stored via upsert flow."""
        if not self.configured:
            return CRMResult(ok=False, provider=self.name, skipped=True, error="hubspot not configured")
        payload = {
            "properties": {
                "hs_note_body": body,
                "hs_timestamp": str(int(__import__("time").time() * 1000)),
            }
        }
        try:
            response = self._request("POST", "/crm/v3/objects/notes", json=payload)
            if response.status_code in (200, 201):
                return CRMResult(ok=True, provider=self.name, external_id=response.json().get("id"))
            return CRMResult(ok=False, provider=self.name, error=f"HTTP {response.status_code}")
        except httpx.HTTPError as exc:
            return CRMResult(ok=False, provider=self.name, error=str(exc))

    def log_activity(self, *, customer_id: str, kind: str, summary: str) -> CRMResult:
        return self.add_note(customer_id=customer_id, body=f"[{kind}] {summary}")
