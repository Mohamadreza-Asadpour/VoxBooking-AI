"""API tests: reservations endpoints (list/create/patch/cancel/history/availability)."""

from datetime import timedelta


def seed_reservation(client, at, **kwargs):
    payload = {
        "party_size": kwargs.get("party", 2),
        "reserved_at": at.isoformat(),
        "customer": kwargs.get("customer", {"name": "API Person", "phone": "+15551110000"}),
    }
    if "status" in kwargs:
        payload["status"] = kwargs["status"]
    response = client.post("/api/v1/reservations", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


class TestReservationEndpoints:
    def test_create_and_get(self, client, friday_slot):
        created = seed_reservation(client, friday_slot)
        assert created["status"] == "pending"
        fetched = client.get(f"/api/v1/reservations/{created['reference']}")
        assert fetched.status_code == 200
        assert fetched.json()["customer"]["name"] == "API Person"

    def test_list_pagination_and_filters(self, client, friday_slot):
        seed_reservation(client, friday_slot, customer={"name": "Zara", "phone": "+15552220000"})
        seed_reservation(
            client, friday_slot + timedelta(hours=1), customer={"name": "Yannick", "phone": "+15552220001"}
        )
        listed = client.get("/api/v1/reservations?page=1&page_size=1&order=desc")
        body = listed.json()
        assert listed.status_code == 200
        assert body["total"] == 2 and len(body["items"]) == 1
        filtered = client.get("/api/v1/reservations?q=Zara")
        assert filtered.json()["total"] == 1
        by_status = client.get("/api/v1/reservations?status=pending&status=confirmed")
        assert by_status.json()["total"] == 2
        invalid = client.get("/api/v1/reservations?status=bogus")
        assert invalid.status_code == 422

    def test_availability_endpoint(self, client, friday_slot):
        response = client.get(f"/api/v1/reservations/availability?date={friday_slot.date().isoformat()}&party_size=4")
        body = response.json()
        assert response.status_code == 200
        assert body["party_size"] == 4 and len(body["slots"]) >= 8

    def test_patch_and_cancel(self, client, friday_slot):
        created = seed_reservation(client, friday_slot)
        patched = client.patch(
            f"/api/v1/reservations/{created['id']}", json={"party_size": 6, "special_requests": "window seat"}
        )
        assert patched.json()["party_size"] == 6
        cancelled = client.post(f"/api/v1/reservations/{created['id']}/cancel", params={"reason": "conflict"})
        assert cancelled.json()["status"] == "cancelled"
        history = client.get(f"/api/v1/reservations/{created['id']}/history")
        actions = [entry["action"] for entry in history.json()]
        assert actions == ["created", "updated", "cancelled"]

    def test_duplicate_409(self, client, friday_slot):
        customer = {"name": "Dup Person", "phone": "+15553330000"}
        seed_reservation(client, friday_slot, customer=customer)
        second = client.post(
            "/api/v1/reservations",
            json={
                "party_size": 2,
                "reserved_at": friday_slot.isoformat(),
                "customer": customer,
            },
        )
        assert second.status_code == 409
        assert second.json()["error"]["code"] == "duplicate_booking"

    def test_validation_error_shape(self, client):
        response = client.post("/api/v1/reservations", json={"party_size": -1})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"

    def test_naive_datetime_rejected(self, client):
        response = client.post(
            "/api/v1/reservations",
            json={
                "party_size": 2,
                "reserved_at": "2026-12-18T19:00:00",
                "customer": {"name": "No TZ", "phone": "+15554440000"},
            },
        )
        assert response.status_code in (422, 400)
        assert "error" in response.json()

    def test_unknown_reservation_404(self, client):
        response = client.get("/api/v1/reservations/VX-ZZZZZZ")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "reservation_not_found"

    def test_voice_ai_source_confirms(self, client, friday_slot):
        payload = {
            "party_size": 3,
            "reserved_at": friday_slot.isoformat(),
            "customer": {"name": "Voice Person", "phone": "+15555550000"},
            "source": "voice_ai",
        }
        response = client.post("/api/v1/reservations", json=payload)
        assert response.json()["status"] == "confirmed"
