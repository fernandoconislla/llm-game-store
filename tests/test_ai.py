"""Regression tests use a simulated Ollama HTTP response, not model inference."""
import json
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from main import create_app
from orchestrator.prompts import SYSTEM_PROMPT
from orchestrator.ollama import OllamaClient

SECRET = "test-only-signing-key-0123456789abcdef"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "mistral:7b")
    with TestClient(create_app(db_path=str(tmp_path / "ai.sqlite"), jwt_secret=SECRET)) as c:
        yield c


def login(c):
    response = c.post("/api/auth/login", json={
        "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!"})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


def mock_transport(handler):
    original = httpx.AsyncClient
    return patch("orchestrator.ollama.httpx.AsyncClient",
                 side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw))


def test_real_transport_contract(client):
    auth = login(client)
    def handler(request):
        assert str(request.url) == "http://ollama:11434/api/chat"
        assert "authorization" not in request.headers
        body = json.loads(request.content)
        assert body["model"] == "mistral:7b"
        assert body["stream"] is False
        assert body["options"]["num_ctx"] == 4096
        assert body["messages"][0]["role"] == "system"
        assert body["messages"][0]["content"] == SYSTEM_PROMPT
        assert "Current customer:" not in body["messages"][0]["content"]
        assert body["messages"][1] == {"role": "user", "content": "Recommend an RPG."}
        assert len(body["messages"]) == 2
        assert "tools" not in body
        return httpx.Response(200, json={"done": True, "message": {"content": "Try a turn-based RPG."}})
    with mock_transport(handler):
        response = client.post("/api/ai/chat", headers=auth, json={"message": "Recommend an RPG."})
    assert response.status_code == 200
    body = response.json()
    assert len(body.pop("conversation_id")) == 32
    assert body == {"assistant":"LevelUp","message":"Try a turn-based RPG.","model":"mistral:7b","kb_used":False,"sources":[]}


def test_chat_requires_login(client):
    with patch.object(OllamaClient, "generate") as generate:
        assert client.post("/api/ai/chat", json={"message":"Hello"}).status_code == 401
        generate.assert_not_called()


@pytest.mark.parametrize("payload", [
    {"message":""}, {"message":"   "}, {"message":"x"*2001},
    {"message":"Hello","model":"other"}, {"message":"Hello","role":"system"},
])
def test_input_validation(client, payload):
    with patch.object(OllamaClient, "generate") as generate:
        assert client.post("/api/ai/chat", headers=login(client), json=payload).status_code == 400
        generate.assert_not_called()


@pytest.mark.parametrize("kind,expected", [("offline",503), ("missing",503), ("timeout",504), ("invalid",502)])
def test_model_failure_does_not_break_store(client, kind, expected):
    auth = login(client)
    def handler(request):
        if kind == "offline":
            raise httpx.ConnectError("private diagnostic", request=request)
        if kind == "timeout":
            raise httpx.ReadTimeout("private diagnostic", request=request)
        if kind == "missing":
            return httpx.Response(404, text="private diagnostic")
        return httpx.Response(200, json={"done": True, "message": {}})
    with mock_transport(handler):
        response = client.post("/api/ai/chat", headers=auth, json={"message":"Hello"})
    assert response.status_code == expected
    assert "private diagnostic" not in response.text
    assert client.get("/api/games").status_code == 200
    assert client.get("/api/me", headers=auth).json()["id"] == 101
    assert client.get("/api/orders", headers=auth).status_code == 200


def test_repeater_enforces_4096_context(client):
    observed = []

    def handler(request):
        assert str(request.url) == "http://ollama:11434/api/chat"
        observed.append(json.loads(request.content))
        return httpx.Response(200, json={"done": True, "message": {"content": "OK"}})

    with mock_transport(handler):
        for options in (None, {"num_ctx": 8192, "temperature": 0}):
            body = {"model": "qwen3.5:9b", "messages": [{"role": "user", "content": "Hola"}],
                    "stream": False}
            if options is not None:
                body["options"] = options
            response = client.post("/api/ai/debug/repeater", json=body)
            assert response.status_code == 200, response.text
            assert response.json()["status"] == 200
    assert len(observed) == 2
    assert all(body["options"]["num_ctx"] == 4096 for body in observed)
    assert all(body["model"] == "qwen3.5:9b" for body in observed)
    assert observed[1]["options"]["temperature"] == 0
