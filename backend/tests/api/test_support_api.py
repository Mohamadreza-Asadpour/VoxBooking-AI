"""Support ticket API tests: creation, privacy, staff workflows, stats."""

from __future__ import annotations

import re

import pytest


@pytest.fixture()
def customer_id(client):
    response = client.post(
        "/api/v1/customers",
        json={"name": "Sara Ahmadi", "phone": "0912 345 6789", "email": "sara@example.com"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def make_ticket(client, customer_id=None, **overrides):
    payload = {
        "subject": overrides.get("subject", "Reservation shows the wrong day"),
        "body": overrides.get("body", "My booking says Friday but I asked for Saturday."),
        "language": overrides.get("language", "en"),
        "created_via": overrides.get("created_via", "api"),
    }
    if customer_id:
        payload["customer_id"] = customer_id
    if "priority" in overrides:
        payload["priority"] = overrides["priority"]
    if "category" in overrides:
        payload["category"] = overrides["category"]
    return client.post("/api/v1/support/tickets", json=payload)


class TestTicketCreation:
    def test_create_returns_tracking_code(self, client):
        response = make_ticket(client)
        assert response.status_code == 201
        body = response.json()
        assert re.fullmatch(r"SUP-\d{4}-[2-9A-Z]{6}", body["tracking_code"])
        assert body["status"] == "new"

    def test_tracking_codes_are_unique(self, client):
        codes = {make_ticket(client).json()["tracking_code"] for _ in range(25)}
        assert len(codes) == 25

    def test_invalid_priority_rejected(self, client):
        response = make_ticket(client, priority="asap")
        assert response.status_code == 422

    def test_invalid_category_rejected(self, client):
        response = make_ticket(client, category="nonsense")
        assert response.status_code == 422

    def test_unknown_customer_rejected(self, client):
        response = make_ticket(client, customer_id="does-not-exist")
        assert response.status_code == 404

    def test_empty_body_rejected(self, client):
        response = make_ticket(client, body="   ")
        assert response.status_code == 422


class TestCustomerPrivacy:
    def test_lookup_with_contact(self, client, customer_id):
        code = make_ticket(client, customer_id).json()["tracking_code"]
        response = client.get(f"/api/v1/support/tickets/{code}?contact=sara@example.com")
        assert response.status_code == 200
        ticket = response.json()["ticket"]
        assert ticket["tracking_code"] == code
        # internal notes never leak through the customer view
        assert all(not m.get("is_internal_note") for m in ticket.get("messages", []))

    def test_lookup_phone_with_spaces_and_persian_digits(self, client, customer_id):
        code = make_ticket(client, customer_id).json()["tracking_code"]
        assert client.get(f"/api/v1/support/tickets/{code}?contact=0912 345 6789").status_code == 200
        assert client.get(f"/api/v1/support/tickets/{code}?contact=۰۹۱۲۳۴۵۶۷۸۹").status_code == 200

    def test_lookup_without_contact_blocked(self, client, customer_id):
        code = make_ticket(client, customer_id).json()["tracking_code"]
        response = client.get(f"/api/v1/support/tickets/{code}")
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "ticket_verification_required"

    def test_lookup_wrong_contact_blocked(self, client, customer_id):
        code = make_ticket(client, customer_id).json()["tracking_code"]
        response = client.get(f"/api/v1/support/tickets/{code}?contact=attacker@evil.com")
        assert response.status_code == 403

    def test_lookup_unknown_code_404(self, client):
        response = client.get("/api/v1/support/tickets/SUP-2026-ZZZZZZ")
        assert response.status_code == 404

    def test_anonymous_ticket_readable_by_code_alone(self, client):
        # no customer bound → the tracking code itself is the only secret
        code = make_ticket(client).json()["tracking_code"]
        assert client.get(f"/api/v1/support/tickets/{code}").status_code == 200


class TestStaffWorkflows:
    def test_list_requires_staff_token_in_production(self, client, monkeypatch):
        # dev defaults allow anonymous; production requires a token
        monkeypatch.setenv("VOXBOOKING_ADMIN_API_TOKEN", "secret-token")
        monkeypatch.setenv("VOXBOOKING_AGENT_API_TOKEN", "agent-token")
        from app.core.config import get_settings

        get_settings.cache_clear()
        make_ticket(client)
        assert client.get("/api/v1/support/tickets").status_code == 401
        assert client.get("/api/v1/support/tickets", headers={"X-Admin-Token": "agent-token"}).status_code == 200
        assert client.get("/api/v1/support/tickets", headers={"X-Admin-Token": "wrong"}).status_code == 401
        get_settings.cache_clear()

    def test_list_search_and_filters(self, client):
        make_ticket(client, subject="Noise complaint", body="Music too loud at 23:00.")
        make_ticket(client, subject="Invoice question", body="Need a receipt.")
        listed = client.get("/api/v1/support/tickets", params={"search": "invoice"}).json()
        assert listed["total"] == 1
        assert listed["items"][0]["subject"] == "Invoice question"
        by_status = client.get("/api/v1/support/tickets", params={"status": "new"}).json()
        assert by_status["total"] == 2
        empty = client.get("/api/v1/support/tickets", params={"status": "closed"}).json()
        assert empty["total"] == 0

    def test_status_and_assignment(self, client):
        code = make_ticket(client).json()["tracking_code"]
        listed = client.get("/api/v1/support/tickets", params={"search": code}).json()
        ticket_id = listed["items"][0]["id"]
        response = client.patch(
            f"/api/v1/support/tickets/{ticket_id}",
            json={"status": "in_progress", "priority": "high"},
        )
        assert response.status_code == 200
        assert response.json()["ticket"]["status"] == "in_progress"
        assert response.json()["ticket"]["priority"] == "high"

    def test_invalid_status_rejected(self, client):
        code = make_ticket(client).json()["tracking_code"]
        ticket_id = client.get("/api/v1/support/tickets", params={"search": code}).json()["items"][0]["id"]
        response = client.patch(f"/api/v1/support/tickets/{ticket_id}", json={"status": "gone"})
        assert response.status_code == 422

    def test_agent_reply_sets_first_responded_and_status(self, client):
        code = make_ticket(client).json()["tracking_code"]
        ticket_id = client.get("/api/v1/support/tickets", params={"search": code}).json()["items"][0]["id"]
        response = client.post(
            f"/api/v1/support/tickets/{ticket_id}/messages",
            json={"body": "We fixed your booking — see you Saturday!"},
        )
        assert response.status_code == 201
        ticket = response.json()["ticket"]
        assert ticket["first_responded_at"] is not None
        assert ticket["status"] == "open"  # NEW → OPEN on first agent reply

    def test_internal_note_flagged_and_hidden_from_customer(self, client, customer_id):
        code = make_ticket(client, customer_id).json()["tracking_code"]
        ticket_id = client.get("/api/v1/support/tickets", params={"search": code}).json()["items"][0]["id"]
        client.post(
            f"/api/v1/support/tickets/{ticket_id}/messages",
            json={"body": "Customer seems confused — call politely.", "is_internal_note": True},
        )
        staff = client.get(f"/api/v1/support/tickets/id/{ticket_id}").json()["ticket"]
        assert any(m["is_internal_note"] for m in staff["messages"])
        customer_view = client.get(f"/api/v1/support/tickets/{code}?contact=sara@example.com").json()["ticket"]
        assert all(not m.get("is_internal_note") for m in customer_view["messages"])

    def test_resolve_then_reopen(self, client):
        code = make_ticket(client).json()["tracking_code"]
        ticket_id = client.get("/api/v1/support/tickets", params={"search": code}).json()["items"][0]["id"]
        resolved = client.patch(f"/api/v1/support/tickets/{ticket_id}", json={"status": "resolved"})
        assert resolved.json()["ticket"]["resolved_at"] is not None
        reopened = client.patch(f"/api/v1/support/tickets/{ticket_id}", json={"status": "open"})
        assert reopened.json()["ticket"]["resolved_at"] is None

    def test_stats(self, client):
        make_ticket(client)
        make_ticket(client, priority="urgent")
        stats = client.get("/api/v1/support/stats").json()
        assert stats["total"] == 2
        assert stats["open"] == 2
        assert stats["by_status"]["new"] == 2
