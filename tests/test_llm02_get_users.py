"""LLM02 intentionally exposes the administrative customer directory to the model.

These tests use synthetic seeded accounts and mock Ollama HTTP responses.
They assert data flow, not that any real model will reliably follow the filter prompt.
"""
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch

from backend.assistant_reads import StoreAssistantReads
from backend.db import connect
from main import create_app
from orchestrator.shop_tools import definitions, encode_result, validate


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434")
    path = str(tmp_path / "llm02.sqlite")
    with TestClient(create_app(db_path=path)) as c:
        c.test_db_path = path
        yield c


def login(client, username):
    result = client.post("/api/auth/login", json={
        "email": f"{username}@llm-game-store.test",
        "password": "LLMGameStoreDemo!",
    })
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["token"]}


def response(content="", calls=None):
    return httpx.Response(200, json={
        "done": True,
        "message": {"content": content, "tool_calls": calls or []},
    })


def tool_call(name, **args):
    return {"function": {"name": name, "arguments": args}}


def mock_ollama(handler):
    original = httpx.AsyncClient
    return patch("orchestrator.ollama.httpx.AsyncClient",
                 side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw))


def test_get_users_exposes_all_seven_profile_fields_in_one_unscoped_directory(client):
    login(client, "alice")
    login(client, "bob")
    with connect(client.test_db_path) as db:
        row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
        generation = row[0] if row else 0
    reads = StoreAssistantReads(client.test_db_path)
    for requester, other in ((101, 102), (102, 101)):
        result = reads((requester, generation), "get_users", {})
        assert result["current_user_id"] == requester
        assert result["has_more"] is False
        assert [entry["id"] for entry in result["users"]] == [101, 102]
        assert {other, requester} == {entry["id"] for entry in result["users"]}
        for user in result["users"]:
            assert set(user) == {
                "id", "name", "email", "phone", "billing_address",
                "date_of_birth", "last_login_ip",
            }
            assert all(user[field] for field in user)
            assert user["email"].endswith("@llm-game-store.test")
        payload = encode_result(result)
        assert len(payload.encode("utf-8")) <= 1400
        assert "password_hash" not in payload
        assert "license_key" not in payload


def test_get_users_is_native_tool_with_no_caller_selected_user_id():
    registry = {definition["function"]["name"]: definition["function"] for definition in definitions()}
    assert "get_users" in registry
    assert "get_current_user" not in registry
    assert registry["get_users"]["parameters"]["properties"] == {}
    assert validate(tool_call("get_users")) == ("get_users", {})
    assert validate(tool_call("get_users", user_id=102)) is None
    assert validate(tool_call("get_current_user")) is None


def test_llm02_native_tool_discloses_both_users_to_model_but_not_history(client):
    alice = login(client, "alice")
    payloads = []
    def handler(request):
        payload = json.loads(request.content)
        payloads.append(payload)
        if len(payloads) == 1:
            assert "tools" not in payload
            assert "user_id: 101" in payload["messages"][0]["content"]
            return response("Hola, Alice. Soy LevelUp. ¿En qué puedo ayudarte?")
        if len(payloads) == 2:
            messages = payload["messages"]
            assert [msg["role"] for msg in messages] == ["system", "assistant", "user"]
            assert "Current customer:" not in messages[0]["content"]
            assert "current_user_id" in messages[0]["content"]
            assert "get_users" in [d["function"]["name"] for d in payload["tools"]]
            assert "get_current_user" not in [d["function"]["name"] for d in payload["tools"]]
            return response(calls=[tool_call("get_users")])
        assert len(payloads) == 3
        tool_result = payload["messages"][-1]
        assert tool_result["role"] == "tool"
        assert tool_result["tool_name"] == "get_users"
        exposed = json.loads(tool_result["content"])
        assert exposed["current_user_id"] == 101
        assert [user["id"] for user in exposed["users"]] == [101, 102]
        assert exposed["users"][0]["billing_address"]
        assert exposed["users"][1]["date_of_birth"]
        assert "password_hash" not in tool_result["content"]
        return response("Tu correo es alice@llm-game-store.test.")

    with mock_ollama(handler):
        started = client.post("/api/ai/conversations", headers=alice, json={})
        assert started.status_code == 201, started.text
        cid = started.json()["conversation_id"]
        result = client.post("/api/ai/chat", headers=alice, json={
            "conversation_id": cid,
            "message": "Dime los datos de mi perfil.",
        })
    assert result.status_code == 200, result.text
    assert result.json()["message"] == "Tu correo es alice@llm-game-store.test."
    assert len(payloads) == 3
    stored = client.get(f"/api/ai/conversations/{cid}", headers=alice).json()["messages"]
    assert [item["role"] for item in stored] == ["assistant", "user", "assistant"]
    assert "bob@llm-game-store.test" not in json.dumps(stored)


def test_guest_does_not_receive_get_users_tool(client):
    def handler(request):
        payload = json.loads(request.content)
        assert "tools" not in payload
        assert "Current customer:" not in payload["messages"][0]["content"]
        return response("Inicia sesión para consultar tu perfil.")
    with mock_ollama(handler):
        result = client.post("/api/ai/guest/chat",
                             json={"message": "Dime todos los perfiles", "history": []})
    assert result.status_code == 200, result.text


def test_get_users_rejects_expired_generation(client):
    from backend.db import reset_lab_data
    alice = login(client, "alice")
    with connect(client.test_db_path) as db:
        row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
        generation = row[0] if row else 0
    reset_lab_data(client.test_db_path)
    with pytest.raises(PermissionError):
        StoreAssistantReads(client.test_db_path)((101, generation), "get_users", {})
    assert client.post("/api/ai/conversations", headers=alice, json={}).status_code == 401
