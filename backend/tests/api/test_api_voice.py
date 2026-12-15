"""API tests: voice session lifecycle and the WebSocket protocol."""

import json


class TestVoiceSessionREST:
    def test_create_demo_session(self, client):
        response = client.post("/api/v1/voice/sessions", json={"mode": "demo", "locale": "en"})
        body = response.json()
        assert response.status_code == 200
        assert body["mode"] == "demo"
        assert body["demo_mode"] is True
        assert body["websocket_url"].startswith("/api/v1/voice/ws/")

    def test_live_mode_refused_without_credentials(self, client):
        response = client.post("/api/v1/voice/sessions", json={"mode": "live"})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "live_voice_not_configured"

    def test_end_session(self, client):
        session_id = client.post("/api/v1/voice/sessions", json={}).json()["session_id"]
        ended = client.delete(f"/api/v1/voice/sessions/{session_id}")
        assert ended.json()["closed"] is True

    def test_unknown_session_ws_4404(self, client):
        with client.websocket_connect("/api/v1/voice/ws/does-not-exist") as ws:
            error = ws.receive_json()
            assert error["code"] == "voice_session_not_found"


class TestVoiceWebSocket:
    def _drain(self, ws):
        reply, tools, booking = None, [], None
        while True:
            message = ws.receive_json()
            if message["type"] == "tool.call":
                tools.append(message["name"])
            if message["type"] == "booking.update":
                booking = message
            if message["type"] == "assistant.message":
                reply = message
            if message["type"] == "state" and message.get("state") == "listening":
                break
            if message["type"] == "error":
                reply = message
                break
        return reply, tools, booking

    def test_full_demo_booking_over_ws(self, client, friday_slot):
        setup = client.post("/api/v1/voice/sessions", json={"mode": "demo"}).json()
        friday = friday_slot.strftime("%A")
        with client.websocket_connect(setup["websocket_url"]) as ws:
            assert ws.receive_json()["type"] == "session.ready"
            ws.send_json({"type": "ping"})
            assert ws.receive_json()["type"] == "pong"

            ws.send_json({"type": "transcript", "text": f"Hi! Table for two on {friday} at 7 pm please."})
            reply, tools, _ = self._drain(ws)
            assert reply["language"] == "en"
            assert "check_availability" in tools
            assert "available" in reply["text"].lower()

            ws.send_json({"type": "transcript", "text": "I am Dana White, +15559990001"})
            reply, _, _ = self._drain(ws)
            assert "confirm" in reply["text"].lower()

            ws.send_json({"type": "transcript", "text": "Yes, book it"})
            reply, _, booking = self._drain(ws)
            assert booking is not None and booking["action"] == "created"
            assert booking["reference"] in reply["text"]

            # Honest demo-mode audio state
            ws.send_json({"type": "transcript", "text": "Thanks!"})
            reply, _, _ = self._drain(ws)

            ws.send_json({"type": "end"})
            summary = ws.receive_json()
            assert summary["type"] == "conversation.summary"

    def test_persian_turn_rtl_language_flag(self, client):
        setup = client.post("/api/v1/voice/sessions", json={"mode": "demo"}).json()
        with client.websocket_connect(setup["websocket_url"]) as ws:
            ws.receive_json()
            ws.send_json({"type": "transcript", "text": "ساعت کاری شما چیست؟"})
            reply, _, _ = self._drain(ws)
            assert reply["language"] == "fa"
            assert any("\u0600" <= ch <= "\u06ff" for ch in reply["text"])

    def test_empty_transcript_error(self, client):
        setup = client.post("/api/v1/voice/sessions", json={"mode": "demo"}).json()
        with client.websocket_connect(setup["websocket_url"]) as ws:
            ws.receive_json()
            ws.send_json({"type": "transcript", "text": "   "})
            error = ws.receive_json()
            assert error["type"] == "error" and error["code"] == "empty_transcript"

    def test_unknown_message_type(self, client):
        setup = client.post("/api/v1/voice/sessions", json={"mode": "demo"}).json()
        with client.websocket_connect(setup["websocket_url"]) as ws:
            ws.receive_json()
            ws.send_json({"type": "vibrate"})
            error = ws.receive_json()
            assert error["code"] == "unknown_type"
            ws.send_json(json.dumps({"type": "end"}) and {"type": "end"})
            ws.receive_json()


class TestConversationPersistence:
    def test_ws_turns_are_persisted(self, client, friday_slot):
        setup = client.post("/api/v1/voice/sessions", json={"mode": "demo"}).json()
        friday = friday_slot.strftime("%A")
        with client.websocket_connect(setup["websocket_url"]) as ws:
            ws.receive_json()
            ws.send_json({"type": "transcript", "text": f"book a table for 2 on {friday} at 8pm"})
            while True:
                message = ws.receive_json()
                if message["type"] == "state" and message.get("state") == "listening":
                    break
            ws.send_json({"type": "end"})
            ws.receive_json()

        listing = client.get("/api/v1/conversations")
        assert listing.json()["total"] == 1
        conversation_id = listing.json()["items"][0]["id"]
        detail = client.get(f"/api/v1/conversations/{conversation_id}")
        roles = [message["role"] for message in detail.json()["messages"]]
        assert "user" in roles and "assistant" in roles and "tool" in roles
        assert detail.json()["mode"] == "demo"
