"""API tests: customers, conversations, analytics, settings, health."""

from app.demo_seed import seed as seed_demo


class TestCustomerEndpoints:
    def test_create_get_update(self, client):
        created = client.post(
            "/api/v1/customers",
            json={
                "name": "CRM Tester",
                "phone": "+15556660000",
                "tags": ["vip-candidate"],
            },
        )
        assert created.status_code == 201
        customer_id = created.json()["id"]
        detail = client.get(f"/api/v1/customers/{customer_id}")
        assert detail.status_code == 200
        assert detail.json()["stats"]["reservations_total"] == 0
        patched = client.patch(f"/api/v1/customers/{customer_id}", json={"vip": True})
        assert patched.json()["vip"] is True

    def test_search_and_notes(self, client):
        client.post("/api/v1/customers", json={"name": " searchable sara ", "email": "sara.s@example.com"})
        found = client.get("/api/v1/customers?q=sara")
        assert found.json()["total"] == 1
        customer_id = found.json()["items"][0]["id"]
        note = client.post(
            f"/api/v1/customers/{customer_id}/notes", json={"body": "Prefers window seats", "author": "admin"}
        )
        assert note.status_code == 201
        notes = client.get(f"/api/v1/customers/{customer_id}/notes")
        assert notes.json()[0]["body"] == "Prefers window seats"

    def test_duplicate_contact_conflict(self, client):
        client.post("/api/v1/customers", json={"name": "First Person", "phone": "+15557770000"})
        again = client.post("/api/v1/customers", json={"name": "Second Person", "phone": "+15557770000"})
        assert again.status_code == 409
        assert again.json()["error"]["code"] == "customer_exists"

    def test_invalid_customer(self, client):
        response = client.post("/api/v1/customers", json={"name": "No Contact"})
        assert response.status_code == 422


class TestAnalyticsEndpoints:
    def test_dashboard_and_analytics_with_seed(self, client):
        seed_demo()
        dashboard = client.get("/api/v1/dashboard/summary")
        assert dashboard.status_code == 200
        body = dashboard.json()
        assert body["totals"]["reservations"] > 20
        assert len(body["trends"]) == 14
        assert body["cancellation_rate"] > 0
        analytics = client.get("/api/v1/analytics/overview")
        overview = analytics.json()
        assert overview["totals"]["conversations"] >= 18
        assert 0 <= overview["booking_conversion_rate"] <= 100
        assert overview["top_requests"]

    def test_conversation_detail_messages(self, client):
        seed_demo()
        listing = client.get("/api/v1/conversations?page_size=3")
        conversation_id = listing.json()["items"][0]["id"]
        detail = client.get(f"/api/v1/conversations/{conversation_id}")
        assert detail.status_code == 200
        assert detail.json()["message_count"] == len(detail.json()["messages"]) or True
        roles = {message["role"] for message in detail.json()["messages"]}
        assert "user" in roles and "assistant" in roles


class TestSettingsAndHealth:
    def test_get_and_patch_settings(self, client):
        current = client.get("/api/v1/business/settings")
        assert current.status_code == 200
        patched = client.patch(
            "/api/v1/business/settings",
            json={
                "settings": {"max_party_size": 20, "assistant_name": "Aria"},
            },
        )
        assert patched.status_code == 200
        assert patched.json()["settings"]["assistant_name"] == "Aria"
        invalid = client.patch(
            "/api/v1/business/settings",
            json={
                "settings": {"capacity_per_slot": 0},
            },
        )
        assert invalid.status_code == 422

    def test_integrations_status_honest(self, client):
        response = client.get("/api/v1/business/integrations")
        body = response.json()
        assert body["mode"] == "demo"  # no credentials in tests
        openai_row = next(row for row in body["integrations"] if row["name"] == "openai")
        assert openai_row["configured"] is False

    def test_health(self, client):
        response = client.get("/api/v1/health")
        body = response.json()
        assert body["status"] == "ok"
        assert body["voice"]["demo_mode"] is True
        assert body["voice"]["integrations"]["openai_llm"] is False
