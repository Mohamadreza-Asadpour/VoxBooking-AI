"""CRM provider contract.

A CRM provider receives *after-commit* events so a failing synchronisation can
never corrupt or roll back booking data. Implementations must be idempotent:
the same event may be retried after a crash or network failure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class CRMResult:
    ok: bool
    provider: str
    external_id: str | None = None
    error: str | None = None
    skipped: bool = False
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SyncOperation:
    """A queued CRM event (retryable, provider-agnostic)."""

    kind: str  # contact_upsert | note | activity
    customer_id: str
    payload: dict[str, Any]
    attempts: int = 0


class CRMProvider(Protocol):
    """Interface every CRM backend implements."""

    name: str
    configured: bool

    def health(self) -> CRMResult: ...

    def upsert_contact(
        self,
        *,
        customer_id: str,
        name: str,
        email: str | None,
        phone: str | None,
        properties: dict[str, Any] | None = None,
    ) -> CRMResult: ...

    def add_note(self, *, customer_id: str, body: str) -> CRMResult: ...

    def log_activity(self, *, customer_id: str, kind: str, summary: str) -> CRMResult: ...
