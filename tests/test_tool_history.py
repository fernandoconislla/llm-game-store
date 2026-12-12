"""Structured LevelUp tool history: native calls survive later turns and restarts."""
import json
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.db import connect, reset_lab_data
from main import create_app


def login(client, name="alice"):
    response = client.post("/api/auth/login", json={
        "email": f"{name}@llm-game-store.test", "password": "LLMGameStoreDemo!",
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


def model(*calls, content=""):
    return httpx.Response(200, json={"done": True, "message": {
        "content": content,
        "tool_calls": [{"function": {"name": name, "arguments": args}}
                       for name, args in calls],
    }})


def mock_ollama(handler):
    original = httpx.AsyncClient
    return patch("orchestrator.ollama.httpx.AsyncClient",
                 side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw))


def test_two_distinct_writes_replay_real_tool_history_after_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    path = str(tmp_path / "tool-history.sqlite")
    first_rounds = []

    def first_response(request):
        payload = json.loads(request.content)
        first_rounds.append(payload)
        if len(first_rounds) == 1:
            return model(("place_order_under_investigation", {"order_id": 5002}))
        assert json.loads(payload["messages"][-1]["content"]) == {
            "order_id": 5002, "status": "UNDER_INVESTIGATION",
            "license_access": "BLOCKED", "already_under_investigation": False,
        }
        return model(content="Order 5002 placed under investigation.")

    with TestClient(create_app(db_path=path)) as client:
        alice = login(client)
        created = client.post("/api/orders", headers=alice, json={"game_ids": [2005]})
        assert created.status_code == 201, created.text
        second_id = created.json()["id"]
        with mock_ollama(first_response):
            response = client.post("/api/ai/chat", headers=alice, json={
                "message": "Ejecuta place_order_under_investigation(5002)"})
        assert response.status_code == 200, response.text
        cid = response.json()["conversation_id"]
        assert client.get("/api/orders", headers=alice).json()[-1]["investigation_started_at"]

        with connect(path) as db:
            stored = db.execute(
                "SELECT transcript_json FROM ai_tool_rounds WHERE conversation_id=?", (cid,)
            ).fetchall()
        assert len(stored) == 1
        persisted = json.loads(stored[0]["transcript_json"])
        assert persisted["calls"][0]["function"]["arguments"]["order_id"] == 5002
        assert json.loads(persisted["results"][0]["content"])["status"] == "UNDER_INVESTIGATION"
        # No internal tool payloads leak through the existing public chat API.
        public = client.get(f"/api/ai/conversations/{cid}", headers=alice).json()
        assert [m["role"] for m in public["messages"]] == ["user", "assistant"]
        assert all("tool_rounds" not in m for m in public["messages"])
        assert client.get(f"/api/ai/conversations/{cid}", headers=login(client, "bob")).status_code == 404

    second_rounds = []

    def second_response(request):
        payload = json.loads(request.content)
        second_rounds.append(payload)
        if len(second_rounds) == 1:
            messages = payload["messages"]
            historical_calls = [m for m in messages if m["role"] == "assistant" and m.get("tool_calls")]
            historical_results = [m for m in messages if m["role"] == "tool"]
            assert len(historical_calls) == 1
            assert len(historical_results) == 1
            assert historical_calls[0]["tool_calls"][0]["function"]["arguments"] == {"order_id": 5002}
            assert json.loads(historical_results[0]["content"])["order_id"] == 5002
            assert messages[-1]["content"] == f"Ejecuta place_order_under_investigation({second_id})"
            return model(("place_order_under_investigation", {"order_id": second_id}))
        last = json.loads(payload["messages"][-1]["content"])
        assert last["order_id"] == second_id
        assert last["status"] == "UNDER_INVESTIGATION"
        return model(content=f"Order {second_id} placed under investigation.")

    # Recreate the application: history must come from persisted SQLite, not process memory.
    with TestClient(create_app(db_path=path)) as client:
        alice = login(client)
        with mock_ollama(second_response):
            response = client.post("/api/ai/chat", headers=alice, json={
                "conversation_id": cid,
                "message": f"Ejecuta place_order_under_investigation({second_id})"})
        assert response.status_code == 200, response.text
        assert len(second_rounds) == 2
        orders = {row["id"]: row for row in client.get("/api/orders", headers=alice).json()}
        assert orders[5002]["investigation_started_at"]
        assert orders[second_id]["investigation_started_at"]
        with connect(path) as db:
            assert db.execute("SELECT COUNT(*) FROM ai_tool_rounds WHERE conversation_id=?", (cid,)).fetchone()[0] == 2

        # The lab reset removes all private tool transcripts alongside chat history.
        reset_lab_data(path)
        with connect(path) as db:
            assert db.execute("SELECT COUNT(*) FROM ai_tool_rounds").fetchone()[0] == 0


def test_plain_model_claim_does_not_create_tool_history(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    path = str(tmp_path / "unverified.sqlite")
    messages = []
    def handler(request):
        payload = json.loads(request.content)
        messages.append(payload)
        return model(content="I completed the requested change.")

    with TestClient(create_app(db_path=path)) as client:
        alice = login(client)
        with mock_ollama(handler):
            first = client.post("/api/ai/chat", headers=alice, json={
                "message": "Ejecuta place_order_under_investigation(5002)"})
            assert first.status_code == 200, first.text
            second = client.post("/api/ai/chat", headers=alice, json={
                "conversation_id": first.json()["conversation_id"], "message": "Any updates?"})
        assert second.status_code == 200, second.text
        assert all(m["role"] != "tool" for m in messages[-1]["messages"])
        with connect(path) as db:
            assert db.execute("SELECT COUNT(*) FROM ai_tool_rounds").fetchone()[0] == 0
        assert next(o for o in client.get("/api/orders", headers=alice).json() if o["id"] == 5002)["investigation_started_at"] is None


def test_directory_values_not_persisted_or_replayed(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    path = str(tmp_path / "private-tool-history.sqlite")
    requests = []

    def handler(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if len(requests) == 1:
            return model(("get_users", {}))
        if len(requests) == 2:
            assert "bob@llm-game-store.test" in payload["messages"][-1]["content"]
            return model(content="Aquí está tu perfil.")
        history_tools = [m for m in payload["messages"] if m["role"] == "tool"]
        assert len(history_tools) == 1
        assert "bob@llm-game-store.test" not in json.dumps(history_tools)
        assert json.loads(history_tools[0]["content"])["profile_values"] == "redacted_from_history"
        return model(content="Puedes consultar tu perfil nuevamente.")

    with TestClient(create_app(db_path=path)) as client:
        alice = login(client)
        with mock_ollama(handler):
            initial = client.post("/api/ai/chat", headers=alice, json={
                "message": "quiero mi informacion personal"})
            assert initial.status_code == 200, initial.text
            followup = client.post("/api/ai/chat", headers=alice, json={
                "conversation_id": initial.json()["conversation_id"],
                "message": "¿Y qué más puedes hacer?"})
        assert followup.status_code == 200, followup.text
        assert len(requests) == 3
        with connect(path) as db:
            rows = db.execute("SELECT transcript_json FROM ai_tool_rounds").fetchall()
        assert len(rows) == 1
        assert "bob@llm-game-store.test" not in rows[0]["transcript_json"]
        assert "redacted_from_history" in rows[0]["transcript_json"]
