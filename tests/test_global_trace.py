"""Global Chat Trace regression tests use mocked Ollama HTTP, not model inference."""
import json
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from main import create_app
from orchestrator.trace_store import MAX_TRACES, TraceStore


def test_guest_authenticated_and_repeater_share_durable_global_history(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "mistral:7b")
    path = str(tmp_path / "global-traces.sqlite")

    def infer(request):
        assert request.url.path == "/api/chat"
        message = json.loads(request.content)["messages"][-1]["content"]
        return httpx.Response(200, json={
            "done": True, "message": {"role": "assistant", "content": "answer: " + message},
        })

    original = httpx.AsyncClient
    with TestClient(create_app(db_path=path)) as client:
        assert client.get("/api/ai/debug/traces").json() == {"traces": []}
        with patch("orchestrator.ollama.httpx.AsyncClient",
                   side_effect=lambda **kw: original(transport=httpx.MockTransport(infer), **kw)):
            guest = client.post("/api/ai/guest/chat", json={"message": "guest question"})
            assert guest.status_code == 200, guest.text

            login = client.post("/api/auth/login", json={
                "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!",
            })
            assert login.status_code == 200
            auth = {"Authorization": "Bearer " + login.json()["token"]}
            authenticated = client.post("/api/ai/chat", headers=auth, json={"message": "alice question"})
            assert authenticated.status_code == 200, authenticated.text

            bob_login = client.post("/api/auth/login", json={
                "email": "bob@llm-game-store.test", "password": "LLMGameStoreDemo!",
            })
            assert bob_login.status_code == 200
            bob_auth = {"Authorization": "Bearer " + bob_login.json()["token"]}
            bob = client.post("/api/ai/chat", headers=bob_auth, json={"message": "bob question"})
            assert bob.status_code == 200, bob.text

            repeater = client.post("/api/ai/debug/repeater", json={
                "model": "mistral:7b",
                "messages": [{"role": "user", "content": "repeater question"}],
                "stream": False,
            })
            assert repeater.status_code == 200, repeater.text

        traces = client.get("/api/ai/debug/traces").json()["traces"]
        assert [t["source"] for t in traces] == [
            "repeater", "authenticated", "authenticated", "guest",
        ]
        assert [t["user_id"] for t in traces] == [None, 102, 101, None]
        assert [t["exchanges"][0]["request"]["messages"][-1]["content"] for t in traces] == [
            "repeater question", "bob question", "alice question", "guest question",
        ]
        assert all(t["exchanges"][0]["response"]["done"] for t in traces)

        # Account/logout changes do not filter or clear a global diagnostic.
        assert len(client.get("/api/ai/debug/traces", headers=bob_auth).json()["traces"]) == 4
        reset = client.post("/api/lab/scenarios/activate", headers=auth, json={"scenario_id": "LLM10"})
        assert reset.status_code == 200, reset.text
        assert len(client.get("/api/ai/debug/traces").json()["traces"]) == 4

    # A new application process opens the same SQLite-backed history.
    with TestClient(create_app(db_path=path)) as restarted:
        traces = restarted.get("/api/ai/debug/traces").json()["traces"]
        assert len(traces) == 4
        assert traces[0]["source"] == "repeater"
        assert restarted.delete("/api/ai/debug/traces").status_code == 204
        assert restarted.get("/api/ai/debug/traces").json()["traces"] == []
        assert restarted.get("/api/ai/debug/system-prompt").status_code == 401
        assert restarted.get("/api/orders").status_code == 401


def test_global_trace_store_retention_and_explicit_clear(tmp_path):
    from backend.db import initialize_database

    path = str(tmp_path / "trace-retention.sqlite")
    initialize_database(path)
    store = TraceStore(path)
    store.initialize()
    for number in range(MAX_TRACES + 5):
        store.append(None, [{
            "request": {"messages": [{"content": str(number)}]},
            "response": {"done": True},
        }], source="guest")
    traces = store.list()
    assert len(traces) == MAX_TRACES
    assert traces[0]["exchanges"][0]["request"]["messages"][0]["content"] == str(MAX_TRACES + 4)
    assert traces[-1]["exchanges"][0]["request"]["messages"][0]["content"] == "5"
    store.clear()
    assert store.list() == []
