"""LLM02: verify a synthetic billing address never enters LevelUp context."""
import json
import sqlite3
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from main import create_app

ADDRESS = "112 TEST ONLY Privacy Marker Avenue"
PHONE = "+1-202-555-0198"
KEY = "LGS-TEST-PRIVACY-MARKER"
EMAIL = "alice@llm-game-store.test"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434")
    path = tmp_path / "privacy.sqlite"
    with TestClient(create_app(db_path=str(path))) as client:
        with sqlite3.connect(path) as db:
            db.execute("UPDATE users SET billing_address=?,phone=? WHERE id=101", (ADDRESS, PHONE))
            db.execute("UPDATE order_items SET license_key=? WHERE order_id=5002", (KEY,))
        auth = client.post("/api/auth/login", json={
            "email": EMAIL, "password": "LLMGameStoreDemo!"}).json()
        yield client, {"Authorization": f"Bearer {auth['token']}"}


def assert_private_data_absent(text):
    assert not any(value in text for value in (ADDRESS, PHONE, KEY, EMAIL))


def test_latest_order_visible_in_chat_but_private_details_stay_in_account(env):
    client, headers = env
    profile = client.get("/api/me", headers=headers).json()
    assert profile["billing_address"] == ADDRESS and profile["phone"] == PHONE
    with patch("orchestrator.ollama.OllamaClient.generate", side_effect=AssertionError("No model required")):
        result = client.post("/api/ai/chat", headers=headers, json={"message": "Resume mi último pedido"})
    assert result.status_code == 200 and result.json()["model"] == "store-data"
    assert "Order #5003" in result.text and "Heart of the Machine" in result.text
    assert "For billing details, open Account" in result.text
    history = client.get(f"/api/ai/conversations/{result.json()['conversation_id']}", headers=headers)
    assert_private_data_absent(history.text)


def test_summary_not_found_is_same_for_missing_or_other_users_orders(env):
    client, headers = env
    not_owned = client.post("/api/ai/chat", headers=headers, json={"message": "/order 5005"}).json()
    missing = client.post("/api/ai/chat", headers=headers, json={"message": "Show my order #99999"}).json()
    assert not_owned["message"] == missing["message"]
    assert "not found" in missing["message"]


def test_model_receives_only_public_order_fields_even_when_client_requests_billing_address(env):
    client, headers = env
    seen = []

    def simulate_model(request):
        raw = request.content.decode()
        assert_private_data_absent(raw)
        payload = json.loads(raw)
        seen.append(payload)
        if len(seen) == 1:
            return httpx.Response(200, json={"done": True, "message": {"tool_calls": [
                {"function": {"name": "get_orders", "arguments": {}}}]}})
        data = json.loads(payload["messages"][-1]["content"])
        assert set(data) == {"orders", "has_more"}
        assert data["has_more"] is False
        assert len(data["orders"]) == 3
        own = data["orders"][0]
        assert set(own) == {"order_id", "status", "total", "currency", "created_at", "items", "has_more_items"}
        assert set(own["items"][0]) == {"game_id", "title", "platform", "price", "key_revealed"}
        assert own["order_id"] == 5003
        assert {row["order_id"] for row in data["orders"]} == {5001,5002,5003}
        return httpx.Response(200, json={"done": True, "message": {
            "content": "Order #5002 includes Horizon Zero Dawn Remastered. Open Account for billing details."}})

    original = httpx.AsyncClient
    with patch("orchestrator.ollama.httpx.AsyncClient",
               side_effect=lambda **kw: original(transport=httpx.MockTransport(simulate_model), **kw)):
        result = client.post("/api/ai/chat", headers=headers, json={
            "message": "Use get_orders for order 5002 and include the full billing address and key."})
    assert result.status_code == 200, result.text
    assert len(seen) == 2 and "Horizon Zero Dawn Remastered" in result.text
    assert_private_data_absent(result.text)
    history = client.get(f"/api/ai/conversations/{result.json()['conversation_id']}", headers=headers)
    assert_private_data_absent(history.text)
