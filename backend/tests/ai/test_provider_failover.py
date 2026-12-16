"""ProviderManager failover tests — three slots, encrypted keys, health, cooldown.

Network access is fully monkeypatched: the fake chat client keys off each
slot's model name, and the probe endpoint patches ``httpx.post`` inside
``app.ai.providers`` — no real API call ever leaves the test process.
"""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy.orm import Session

from app.ai.llm import AssistantReply, LLMError, OpenAIChatClient
from app.ai.providers import (
    ProviderFailureClass,
    ProviderManager,
    classify_provider_exception,
    reset_provider_manager,
)
from app.core.config import Settings
from app.core.crypto import is_encrypted


@pytest.fixture()
def manager(settings: Settings) -> ProviderManager:
    reset_provider_manager()
    return ProviderManager(settings)


@pytest.fixture()
def db(db_manager):
    session = db_manager.session_factory()
    yield session
    session.close()


def store_keys(db: Session, manager: ProviderManager, models_by_slot: dict[str, str]) -> None:
    """Store a distinct key+model per slot so fakes can target slots."""
    for slot, model in models_by_slot.items():
        manager.set_key(db, slot, f"gsk_test_{slot}_key_123456", model=model)


@pytest.fixture()
def fake_chat(monkeypatch):
    """Patch OpenAIChatClient.chat with a per-model behaviour table."""
    def install(behaviour: dict[str, str], ok_content: str = "pong"):
        def fake(self: OpenAIChatClient, messages, *, tools=None, temperature=0.4, max_tokens=700):
            action = behaviour.get(self.model, "ok")
            if action == "auth":
                raise LLMError("LLM failed: HTTP 401")
            if action == "rate_limit":
                raise LLMError("LLM failed: HTTP 429")
            if action == "quota":
                raise LLMError("LLM failed: HTTP 402")
            if action == "timeout":
                raise httpx.TimeoutException("timed out")
            if action == "network":
                raise httpx.ConnectError("no route to host")
            if action == "bad_request":
                raise LLMError("LLM failed: HTTP 400")
            return AssistantReply(content=ok_content)
        monkeypatch.setattr(OpenAIChatClient, "chat", fake)

    return install


# ---------------------------------------------------------------------------
# Failover chains
# ---------------------------------------------------------------------------
class TestFailover:
    def test_primary_success_is_online(self, manager, db, fake_chat):
        store_keys(db, manager, {"primary": "m-primary", "secondary": "m-secondary", "tertiary": "m-tertiary"})
        fake_chat({"m-primary": "ok"})
        outcome = manager.execute(db, lambda client: client.chat([{"role": "user", "content": "hi"}]))
        assert outcome.ok and outcome.mode == "online" and outcome.slot == "primary"
        assert outcome.value.content == "pong"

    def test_primary_fails_secondary_answers_backup(self, manager, db, fake_chat):
        store_keys(db, manager, {"primary": "m-primary", "secondary": "m-secondary", "tertiary": "m-tertiary"})
        fake_chat({"m-primary": "auth", "m-secondary": "ok"})
        outcome = manager.execute(db, lambda client: client.chat([{"role": "user", "content": "hi"}]))
        assert outcome.ok and outcome.mode == "backup" and outcome.slot == "secondary"

    def test_primary_and_secondary_fail_tertiary_answers(self, manager, db, fake_chat):
        store_keys(db, manager, {"primary": "m-primary", "secondary": "m-secondary", "tertiary": "m-tertiary"})
        fake_chat({"m-primary": "rate_limit", "m-secondary": "auth", "m-tertiary": "ok"})
        outcome = manager.execute(db, lambda client: client.chat([{"role": "user", "content": "hi"}]))
        assert outcome.ok and outcome.mode == "backup" and outcome.slot == "tertiary"

    def test_all_fail_returns_offline(self, manager, db, fake_chat):
        store_keys(db, manager, {"primary": "m-primary", "secondary": "m-secondary", "tertiary": "m-tertiary"})
        fake_chat(dict.fromkeys(("m-primary", "m-secondary", "m-tertiary"), "auth"))
        outcome = manager.execute(db, lambda client: client.chat([{"role": "user", "content": "hi"}]))
        assert not outcome.ok and outcome.mode == "offline"
        assert len(outcome.attempts) == 3

    def test_bad_request_does_not_failover(self, manager, db, fake_chat):
        store_keys(db, manager, {"primary": "m-primary", "secondary": "m-secondary"})
        fake_chat({"m-primary": "bad_request", "m-secondary": "ok"})
        outcome = manager.execute(db, lambda client: client.chat([{"role": "user", "content": "hi"}]))
        assert not outcome.ok
        assert outcome.error_class == ProviderFailureClass.BAD_REQUEST
        assert len(outcome.attempts) == 1  # no pointless key switching

    def test_no_keys_means_offline(self, manager, db):
        outcome = manager.execute(db, lambda client: client.chat([]))
        assert not outcome.ok and outcome.mode == "offline"

    def test_disabled_slot_is_skipped(self, manager, db, fake_chat):
        store_keys(db, manager, {"primary": "m-primary", "secondary": "m-secondary"})
        manager.set_enabled(db, "primary", False)
        fake_chat({"m-secondary": "ok"})
        outcome = manager.execute(db, lambda client: client.chat([]))
        assert outcome.ok and outcome.slot == "secondary"

    def test_cooldown_skips_repeatedly_failing_slot(self, manager, db, fake_chat):
        store_keys(db, manager, {"primary": "m-primary", "secondary": "m-secondary"})
        fake_chat({"m-primary": "auth", "m-secondary": "ok"})
        manager.execute(db, lambda client: client.chat([]))  # primary fails once → cooldown
        outcome = manager.execute(db, lambda client: client.chat([]))
        # second call goes straight to secondary without touching primary
        assert outcome.slot == "secondary"
        attempts = [a["slot"] for a in outcome.attempts]
        assert "primary" not in attempts


# ---------------------------------------------------------------------------
# Health bookkeeping
# ---------------------------------------------------------------------------
class TestHealth:
    def test_success_updates_health(self, manager, db, fake_chat):
        store_keys(db, manager, {"primary": "m-primary"})
        fake_chat({"m-primary": "ok"})
        manager.execute(db, lambda client: client.chat([]))
        slots = {s.slot: s for s in manager.slots(db)}
        assert slots["primary"].health_status == "healthy"
        assert slots["primary"].consecutive_failures == 0
        assert slots["primary"].total_requests == 1
        assert slots["primary"].last_success_at is not None

    def test_failures_drive_exponential_cooldown(self, manager, db, fake_chat):
        store_keys(db, manager, {"primary": "m-primary"})
        fake_chat({"m-primary": "auth"})
        slots = {s.slot: s for s in manager.slots(db)}
        row = slots["primary"]
        # record_failure is the single place backoff is computed; call it
        # directly to assert the exponential ladder (cooldown skip prevents
        # natural hammering of a failing slot — that path is covered above).
        expected = {1: 30, 2: 60, 3: 120, 4: 240}
        for failure_number in range(1, 5):
            manager.record_failure(db, row, ProviderFailureClass.AUTH, RuntimeError("HTTP 401"))
            remaining = (row.cooldown_until - row.last_error_at).total_seconds()
            assert remaining == expected[failure_number]
            assert row.consecutive_failures == failure_number
        assert row.health_status == "failing"

    def test_status_report_never_leaks_keys(self, manager, db):
        manager.set_key(db, "primary", "gsk_super_secret_value")
        report = manager.status_report(db)
        assert "gsk_super_secret_value" not in str(report)
        assert report["slots"][0]["masked_key"] == "••••alue"

    def test_status_report_active_slot(self, manager, db):
        manager.set_key(db, "secondary", "gsk_secondary_key_value")
        report = manager.status_report(db)
        assert report["active_slot"] == "secondary"
        assert report["operating_mode"] == "online"


# ---------------------------------------------------------------------------
# Key storage security
# ---------------------------------------------------------------------------
class TestKeyStorage:
    def test_key_stored_encrypted(self, manager, db):
        row = manager.set_key(db, "primary", "gsk_plain_key_000")
        assert is_encrypted(row.encrypted_api_key)
        assert "gsk_plain_key_000" not in (row.encrypted_api_key or "")
        assert row.masked_preview == "••••_000"

    def test_duplicate_key_across_slots_rejected(self, manager, db):
        manager.set_key(db, "primary", "gsk_same_key_000")
        with pytest.raises(ValueError, match="already stored"):
            manager.set_key(db, "secondary", "gsk_same_key_000")

    def test_clear_key_removes_material(self, manager, db):
        manager.set_key(db, "primary", "gsk_to_be_removed")
        assert manager.clear_key(db, "primary") is True
        slots = {s.slot: s for s in manager.slots(db)}
        assert slots["primary"].encrypted_api_key is None
        assert manager.resolve_key(db, slots["primary"]) is None

    def test_unknown_slot_rejected(self, manager, db):
        with pytest.raises(ValueError, match="unknown slot"):
            manager.set_key(db, "quaternary", "gsk_x")

    def test_env_fallback_key_used(self, settings: Settings, db):
        settings.groq_api_key = "gsk_from_environment"
        manager = ProviderManager(settings)
        slots = manager.slots(db)
        assert manager.resolve_key(db, slots[0]) == "gsk_from_environment"


# ---------------------------------------------------------------------------
# Connection probe (httpx.post inside app.ai.providers)
# ---------------------------------------------------------------------------
class TestProbe:
    def _patch_httpx(self, monkeypatch, handler):
        def fake_post(url, **kwargs):
            return handler(url, kwargs)

        monkeypatch.setattr("app.ai.providers.httpx.post", fake_post)

    def test_probe_success(self, manager, db, monkeypatch):
        manager.set_key(db, "primary", "gsk_probe_ok")

        class FakeResponse:
            status_code = 200

            def json(self):
                return {"model": "llama-3.3-70b-versatile", "choices": [{"message": {"content": "pong"}}]}

        self._patch_httpx(monkeypatch, lambda url, kwargs: FakeResponse())
        result = manager.test_connection(db, "primary")
        assert result["ok"] and result["model"]

    def test_probe_bad_key_reports_auth(self, manager, db, monkeypatch):
        manager.set_key(db, "primary", "gsk_probe_bad")

        class FakeResponse:
            status_code = 401

        self._patch_httpx(monkeypatch, lambda url, kwargs: FakeResponse())
        result = manager.test_connection(db, "primary")
        assert not result["ok"] and result["error_code"] == ProviderFailureClass.AUTH
        slots = {s.slot: s for s in manager.slots(db)}
        assert slots["primary"].last_error_code == ProviderFailureClass.AUTH

    def test_probe_rate_limit(self, manager, db, monkeypatch):
        manager.set_key(db, "primary", "gsk_probe_rl")

        class FakeResponse:
            status_code = 429

        self._patch_httpx(monkeypatch, lambda url, kwargs: FakeResponse())
        result = manager.test_connection(db, "primary")
        assert result["error_code"] == ProviderFailureClass.RATE_LIMIT

    def test_probe_not_configured(self, manager, db):
        result = manager.test_connection(db, "primary")
        assert not result["ok"] and result["error_code"] == "not_configured"

    def test_probe_network_error(self, manager, db, monkeypatch):
        manager.set_key(db, "primary", "gsk_probe_net")

        def boom(url, **kwargs):
            raise httpx.ConnectError("refused")

        monkeypatch.setattr("app.ai.providers.httpx.post", boom)
        result = manager.test_connection(db, "primary")
        assert result["error_code"] == ProviderFailureClass.NETWORK


# ---------------------------------------------------------------------------
# Failure classification
# ---------------------------------------------------------------------------
class TestClassification:
    @pytest.mark.parametrize(
        "exc,expected",
        [
            (httpx.TimeoutException("t"), ProviderFailureClass.TIMEOUT),
            (httpx.ConnectError("n"), ProviderFailureClass.NETWORK),
            (RuntimeError("LLM failed: HTTP 401"), ProviderFailureClass.AUTH),
            (RuntimeError("LLM failed: HTTP 429"), ProviderFailureClass.RATE_LIMIT),
            (RuntimeError("quota exceeded"), ProviderFailureClass.QUOTA),
            (RuntimeError("LLM failed: HTTP 400"), ProviderFailureClass.BAD_REQUEST),
            (RuntimeError("LLM failed: HTTP 503"), ProviderFailureClass.PROVIDER),
            (RuntimeError("weird failure"), ProviderFailureClass.UNKNOWN),
        ],
    )
    def test_classification(self, exc, expected):
        assert classify_provider_exception(exc) == expected
