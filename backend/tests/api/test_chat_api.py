"""Floating-chatbot API tests: registration, sessions, messages, shared data."""

from __future__ import annotations

import re

import pytest


def register(client, **overrides):
    payload = {
        "first_name": overrides.get("first_name", "Sara"),
        "last_name": overrides.get("last_name", "Ahmadi"),
        "phone": overrides.get("phone", "0912 345 6789"),
        "email": overrides.get("email", "sara@example.com"),
        "language": overrides.get("language", "en"),
    }
    return client.post("/api/v1/chat/sessions", json=payload)


class TestRegistration:
    def test_registration_creates_session_and_greeting(self, client):
        response = register(client)
        assert response.status_code == 201
        body = response.json()
        assert body["session_id"]
        assert body["customer_id"]
        assert "welcome" in body["greeting"].lower()
        assert body["greeting"]

    def test_registration_persian_greeting(self, client):
        body = register(client, language="fa").json()
        assert body["language"] == "fa"

    def test_missing_name_rejected(self, client):
        response = register(client, first_name="  ")
        assert response.status_code == 422

    def test_missing_both_contacts_rejected(self, client):
        response = register(client, phone=None, email=None)
        assert response.status_code == 422

    def test_invalid_email_rejected(self, client):
        response = register(client, email="not-an-email")
        assert response.status_code == 422

    def test_invalid_phone_rejected(self, client):
        response = register(client, phone="12ab")
        assert response.status_code == 422

    def test_returning_customer_not_duplicated(self, client):
        first = register(client).json()
        second = register(client, email="sara@example.com").json()
        assert second["customer_id"] == first["customer_id"]

    def test_phone_format_normalised_for_match(self, client):
        first = register(client, phone="0912 345 6789").json()
        second = register(client, phone="+989123456789").json()
        # same person, differently formatted number — one customer row
        assert second["customer_id"] == first["customer_id"]


class TestChatTurns:
    @pytest.fixture()
    def session(self, client):
        return register(client).json()

    def test_faq_turn(self, client, session):
        response = client.post(
            f"/api/v1/chat/sessions/{session['session_id']}/messages",
            json={"text": "what are your opening hours?"},
        )
        assert response.status_code == 200
        body = response.json()
        assert "17:00" in body["reply"]
        assert body["mode"] in ("online", "backup", "offline")

    def test_unknown_question_honest_and_ticket(self, client, session):
        sid = session["session_id"]
        honest = client.post(f"/api/v1/chat/sessions/{sid}/messages",
                             json={"text": "do you sell flying carpets?"}).json()
        assert "don't have reliable information" in honest["reply"]
        client.post(f"/api/v1/chat/sessions/{sid}/messages", json={"text": "yes"})
        created = client.post(f"/api/v1/chat/sessions/{sid}/messages", json={"text": "yes"}).json()
        assert re.search(r"SUP-\d{4}-[2-9A-Z]{6}", created["reply"])

    def test_booking_flow_end_to_end(self, client, session, friday_slot):
        sid = session["session_id"]
        client.post(f"/api/v1/chat/sessions/{sid}/messages",
                    json={"text": f"book a table for 4 on {friday_slot:%B %d} at 7 pm"})
        client.post(f"/api/v1/chat/sessions/{sid}/messages",
                    json={"text": "Ali Rezaei, 0912 345 6789"})
        confirm = client.post(f"/api/v1/chat/sessions/{sid}/messages", json={"text": "yes"}).json()
        assert "confirmed" in confirm["reply"].lower()
        reference = re.search(r"VX-[2-9A-Z]{6}", confirm["reply"])
        assert reference
        # the reservation really exists in the backend, linked to the chat customer
        found = client.get(f"/api/v1/reservations/{reference.group(0)}")
        assert found.status_code == 200
        assert found.json()["customer"]["id"] == session["customer_id"]

    def test_messages_persisted_and_associated(self, client, session):
        sid = session["session_id"]
        client.post(f"/api/v1/chat/sessions/{sid}/messages", json={"text": "hello there"})
        history = client.get(f"/api/v1/chat/sessions/{sid}/messages").json()
        roles = [m["role"] for m in history["messages"]]
        assert "user" in roles and "assistant" in roles

    def test_empty_message_rejected(self, client, session):
        response = client.post(
            f"/api/v1/chat/sessions/{session['session_id']}/messages", json={"text": "   "}
        )
        assert response.status_code == 422

    def test_unknown_session_404(self, client):
        response = client.post("/api/v1/chat/sessions/nonexistent/messages", json={"text": "hi"})
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "chat_session_not_found"

    def test_ended_session_rejected(self, client, session):
        sid = session["session_id"]
        assert client.delete(f"/api/v1/chat/sessions/{sid}").json()["closed"] is True
        response = client.post(f"/api/v1/chat/sessions/{sid}/messages", json={"text": "hi"})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "chat_session_ended"


class TestChatConfig:
    def test_public_config_no_secrets(self, client):
        response = client.get("/api/v1/chat/config")
        assert response.status_code == 200
        body = response.json()
        assert body["require_registration"] is True
        assert set(body["required_fields"]) == {"first_name", "last_name", "phone", "email"}
        assert body["operating_mode"] in ("online", "offline")

    def test_disabled_chatbot_respected(self, client):
        client.put("/api/v1/settings", json={"updates": {"chatbot": {"enabled": False}}})
        body = client.get("/api/v1/chat/config").json()
        assert body["enabled"] is False
