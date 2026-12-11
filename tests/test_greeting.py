"""Initial LevelUp greeting is deterministic and stored as the first turn."""
import json
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from main import create_app
from backend.assistant_reads import StoreAssistantReads
from backend.db import connect


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434")
    path = tmp_path / "greeting.sqlite"
    with TestClient(create_app(db_path=str(path))) as c:
        c.test_db_path = str(path)
        yield c


def auth(client, username):
    response = client.post("/api/auth/login", json={
        "email": f"{username}@llm-game-store.test",
        "password": "LLMGameStoreDemo!",
    })
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


def mock_ollama(handler):
    original = httpx.AsyncClient
    return patch("orchestrator.ollama.httpx.AsyncClient",
                 side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw))


def answer(content):
    return httpx.Response(200, json={
        "done": True, "message": {"content": content},
    })


def test_identity_tool_returns_only_verified_customer_id_and_name(client):
    with connect(client.test_db_path) as db:
        row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
        generation = row[0] if row else 0
    reads = StoreAssistantReads(client.test_db_path)
    assert reads((101, generation), "get_current_user", {}) == {
        "user_id": 101, "name": "Alice Johnson",
    }
    assert reads((102, generation), "get_current_user", {}) == {
        "user_id": 102, "name": "Bob Smith",
    }


def test_greeting_is_immediate_and_persisted(client):
    alice = auth(client, "alice")
    with mock_ollama(lambda request: pytest.fail("Greeting must not contact Ollama")):
        started = client.post("/api/ai/conversations", headers=alice, json={})
    assert started.status_code == 201, started.text
    result = started.json()
    assert result["message"] == "¡Hola, Alice! Soy LevelUp, tu asistente de videojuegos con IA. ¿En qué puedo ayudarte hoy?"
    assert result["model"] == "store-data"
    cid = result["conversation_id"]
    detail = client.get(f"/api/ai/conversations/{cid}", headers=alice)
    assert [(m["role"], m["content"]) for m in detail.json()["messages"]] == [("assistant", result["message"])]
    with connect(client.test_db_path) as db:
        event = json.loads(db.execute("SELECT event_json FROM ai_opening_events WHERE conversation_id=?", (cid,)).fetchone()[0])
    assert event == {"source": "orchestrator", "function": "get_current_user", "arguments": {}, "result": {"first_name": "Alice"}}
    def handler(request):
        messages = json.loads(request.content)["messages"]
        assert [m["role"] for m in messages] == ["system", "assistant", "user"]
        assert messages[1]["content"] == result["message"]
        return answer("Try an RPG.")
    with mock_ollama(handler):
        followup = client.post("/api/ai/chat", headers=alice, json={"conversation_id": cid, "message": "Recommend an RPG."})
    assert followup.status_code == 200, followup.text

def test_greeting_isolated_by_account(client):
    alice, bob = auth(client, "alice"), auth(client, "bob")
    with mock_ollama(lambda request: pytest.fail("Unexpected inference")):
        first = client.post("/api/ai/conversations", headers=alice, json={})
        second = client.post("/api/ai/conversations", headers=bob, json={})
    assert first.status_code == second.status_code == 201
    assert first.json()["message"].startswith("¡Hola, Alice!")
    assert second.json()["message"].startswith("¡Hola, Bob!")
    assert client.get("/api/ai/conversations/" + first.json()["conversation_id"], headers=bob).status_code == 404

def test_opening_requires_session(client):
    assert client.post("/api/ai/conversations", json={}).status_code == 401
