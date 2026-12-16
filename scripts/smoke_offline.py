"""End-to-end offline brain smoke test (runs against a throwaway SQLite DB)."""

import os
import sys
import tempfile

sys.path.insert(0, "/home/z/my-project/backend")
os.environ["VOXBOOKING_DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/smoke.db"
os.environ["VOXBOOKING_ENVIRONMENT"] = "local"
os.environ["VOXBOOKING_ADMIN_API_TOKEN"] = ""
os.environ["VOXBOOKING_OPENAI_API_KEY"] = ""
os.environ["VOXBOOKING_ELEVENLABS_API_KEY"] = ""
os.environ["VOXBOOKING_GROQ_API_KEY"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.database.session import reset_manager  # noqa: E402
from app.voice.engine import reset_engine  # noqa: E402

reset_manager()
reset_engine()
from app.main import create_app  # noqa: E402

app = create_app()

with TestClient(app) as client:
    s = client.post("/api/v1/voice/sessions", json={"mode": "demo", "locale": "en"}).json()
    sid = s["session_id"]
    with client.websocket_connect(f"/api/v1/voice/ws/{sid}") as ws:
        ws.send_json({"type": "greeting"})
        while True:
            m = ws.receive_json()
            if m["type"] == "assistant.message":
                print("GREETING:", m["text"][:90])
                break

        def turn(text):
            ws.send_json({"type": "transcript", "text": text, "final": True})
            while True:
                m = ws.receive_json()
                if m["type"] == "assistant.message":
                    return m["text"]

        print("\nFAQ-EN:", turn("what are your opening hours?")[:110])
        print("\nUNKNOWN-EN:", turn("do you sell flying carpets?")[:150])
        confirm = turn("yes")
        print("\nCONFIRM-STEP:", confirm[:140])
        ticket_reply = turn("yes")
        print("\nTICKET-CREATED:", ticket_reply[:170])
        code = next(w for w in ticket_reply.split() if w.startswith("SUP-"))
        print("\nTICKET-STATUS:", turn(f"status of ticket {code}")[:110])

    # Persian offline flow
    s2 = client.post("/api/v1/voice/sessions", json={"mode": "demo", "locale": "fa"}).json()
    with client.websocket_connect(f"/api/v1/voice/ws/{s2['session_id']}") as ws:
        ws.send_json({"type": "greeting"})
        while True:
            m = ws.receive_json()
            if m["type"] == "assistant.message":
                print("\nFA-GREETING:", m["text"][:90], "| lang:", m["language"])
                break

        def fa_turn(text):
            ws.send_json({"type": "transcript", "text": text, "final": True})
            while True:
                m = ws.receive_json()
                if m["type"] == "assistant.message":
                    return m["text"]

        print("\nFAQ-FA:", fa_turn("ساعات کاری‌تون چیه؟")[:110])
        print("\nUNKNOWN-FA:", fa_turn("فروش فرش پرنده دارید؟")[:160])
        fa_confirm = fa_turn("بله")
        print("\nFA-CONFIRM:", fa_confirm[:140])
        fa_ticket = fa_turn("بله")
        print("\nFA-TICKET:", fa_ticket[:170])
        fa_code = next(w for w in fa_ticket.split() if w.startswith("SUP-"))
        print("\nFA-STATUS:", fa_turn(f"وضعیت تیکت {fa_code}")[:110])
print("\nALL OFFLINE SMOKE CHECKS DONE")
