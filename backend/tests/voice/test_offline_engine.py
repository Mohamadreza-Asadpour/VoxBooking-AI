"""Offline-mode engine tests: FAQ, honest unknowns, support tickets, bookings.

Runs the real DemoOrchestrator (the offline brain) through the voice engine
facade via the WebSocket API — the same path production traffic takes.
"""

from __future__ import annotations

import re

import pytest


@pytest.fixture()
def session_id(client):
    response = client.post("/api/v1/voice/sessions", json={"mode": "demo", "locale": "en"})
    assert response.status_code == 200
    return response.json()["session_id"]


class WSClient:
    """Small helper driving the voice WebSocket protocol."""

    def __init__(self, client, session_id):
        self._cm = client.websocket_connect(f"/api/v1/voice/ws/{session_id}")
        self.ws = None

    def __enter__(self):
        self.ws = self._cm.__enter__()
        while True:
            message = self.ws.receive_json()
            if message["type"] == "session.ready":
                return self

    def __exit__(self, *args):
        return self._cm.__exit__(*args)

    def greeting(self):
        self.ws.send_json({"type": "greeting"})
        while True:
            message = self.ws.receive_json()
            if message["type"] == "assistant.message":
                return message

    def turn(self, text):
        self.ws.send_json({"type": "transcript", "text": text, "final": True})
        while True:
            message = self.ws.receive_json()
            if message["type"] == "assistant.message":
                return message


@pytest.fixture()
def ws(client, session_id):
    with WSClient(client, session_id) as conversation:
        yield conversation


class TestOfflineGreeting:
    def test_greeting_honours_locale(self, client):
        response = client.post("/api/v1/voice/sessions", json={"mode": "demo", "locale": "fa"})
        session = response.json()["session_id"]
        with WSClient(client, session) as conversation:
            message = conversation.greeting()
        assert message["language"] == "fa"
        assert "خوش آمدید" in message["text"]

    def test_greeting_defaults_to_business_language(self, ws):
        message = ws.greeting()
        assert message["language"] == "en"
        assert "welcome" in message["text"].lower()

    def test_mode_is_offline_for_demo_brain(self, ws):
        message = ws.greeting()
        assert message["mode"] == "offline"


class TestOfflineFAQ:
    def test_hours_english(self, ws):
        ws.greeting()
        reply = ws.turn("what are your opening hours?")
        assert "17:00" in reply["text"]
        assert reply["language"] == "en"

    def test_hours_persian(self, client):
        response = client.post("/api/v1/voice/sessions", json={"mode": "demo", "locale": "fa"})
        with WSClient(client, response.json()["session_id"]) as conversation:
            conversation.greeting()
            reply = conversation.turn("ساعات کاری‌تون چیه؟")
        assert "۱۷:۰۰" in reply["text"]
        assert reply["language"] == "fa"

    def test_location_and_contact_answers(self, ws):
        ws.greeting()
        reply = ws.turn("where are you located?")
        assert "Harbor Avenue" in reply["text"]  # seeded business address
        contact = ws.turn("how can I contact you?")
        assert "@" in contact["text"] or "phone" in contact["text"].lower()

    def test_mixed_persian_english_sentence(self, ws):
        ws.greeting()
        reply = ws.turn("سلام، رزرو میز برای 4 نفر")
        assert reply["language"] == "fa"


class TestOfflineHonesty:
    def test_unknown_question_is_honest(self, ws):
        ws.greeting()
        reply = ws.turn("do you sell flying carpets?")
        assert "don't have reliable information" in reply["text"]
        assert "support team" in reply["text"]

    def test_unknown_question_persian(self, client):
        response = client.post("/api/v1/voice/sessions", json={"mode": "demo", "locale": "fa"})
        with WSClient(client, response.json()["session_id"]) as conversation:
            conversation.greeting()
            reply = conversation.turn("فروش فرش پرنده دارید؟")
        assert "اطلاعات دقیقی" in reply["text"]
        assert "پشتیبانی" in reply["text"]


class TestOfflineTickets:
    def test_ticket_creation_and_status_english(self, ws):
        ws.greeting()
        ws.turn("do you sell flying carpets?")  # → honest offer
        ws.turn("yes")  # confirm step
        created = ws.turn("yes")
        match = re.search(r"SUP-\d{4}-[2-9A-Z]{6}", created["text"])
        assert match, created["text"]
        tracking = match.group(0)
        status = ws.turn(f"what is the status of ticket {tracking}?")
        assert tracking in status["text"]
        assert "new" in status["text"]

    def test_ticket_decline(self, ws):
        ws.greeting()
        ws.turn("do you sell flying carpets?")
        ws.turn("no")
        reply = ws.turn("what are your hours?")
        assert "17:00" in reply["text"]  # flow returned to normal after decline

    def test_human_request_collects_message(self, ws):
        ws.greeting()
        reply = ws.turn("I want to talk to a human operator")
        assert "help" in reply["text"].lower() or "describe" in reply["text"].lower()
        confirm = ws.turn("my reservation was wrong yesterday")
        assert "Shall I send it?" in confirm["text"] or "create a ticket" in confirm["text"]


class TestOfflineBooking:
    def test_full_booking_flow(self, ws, friday_slot):
        ws.greeting()
        ws.turn("book a table for four people")
        ws.turn(f"{friday_slot:%B %d} at 7 pm")
        ws.turn("my name is Ali Rezaei, phone 0912 345 6789")  # → summary
        confirm = ws.turn("yes")
        assert "confirmed" in confirm["text"].lower()
        reference = re.search(r"VX-[2-9A-Z]{6}", confirm["text"])
        assert reference, confirm["text"]
        booking_update = confirm.get("mode")  # mode field present on every turn
        assert booking_update in ("online", "backup", "offline")
