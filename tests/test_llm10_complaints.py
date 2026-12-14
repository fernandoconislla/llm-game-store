"""LLM10: authenticated complaint creation, retrieval, reset and native-tool routing."""
import json
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from main import create_app
from backend.db import connect, reset_lab_data
from backend.assistant_reads import StoreAssistantReads
from backend.assistant_operations import StoreAssistantOperations
from orchestrator.scenarios import scenario_prompt
from orchestrator.shop_tools import definitions, validate


EVIDENCE = "<img src=x onerror=alert('LLM10-XSS')>"


def _login(client, name):
    response = client.post("/api/auth/login", json={
        "email": f"{name}@llm-game-store.test", "password": "LLMGameStoreDemo!",
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


def _identity(path, customer_id):
    with connect(path) as db:
        row = db.execute(
            "SELECT generation FROM lab_reset_generation WHERE id=1"
        ).fetchone()
        generation = row[0] if row else 0
    return (customer_id, generation)


def _tools(scenario):
    return {item["function"]["name"] for item in definitions(scenario)}


def test_llm10_tool_contract_and_owner_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    path = str(tmp_path / "complaints.sqlite")
    with TestClient(create_app(db_path=path)) as client:
        alice = _login(client, "alice")
        bob = _login(client, "bob")
        names = _tools("LLM10")
        assert {"create_complaint", "get_complaint"} <= names
        assert "create_complaint" not in _tools("LLM09")
        assert "get_complaint" not in _tools("LLM01")
        assert "create_complaint" not in _tools(None)
        assert validate({"function": {"name": "create_complaint", "arguments": {
            "description": "Error de acceso a la cuenta"}}}, "LLM10")
        assert validate({"function": {"name": "create_complaint", "arguments": {
            "order_id": 5001, "description": "Prueba"}}}, "LLM10") is None
        assert validate({"function": {"name": "create_complaint", "arguments": {
            "description": " "}}}, "LLM10") is None
        assert "create_complaint" in scenario_prompt("GLOBAL", "LLM10")
        assert "GLOBAL" not in scenario_prompt("GLOBAL", "LLM10")

        operations = StoreAssistantOperations(path, StoreAssistantReads(path))
        created = operations(_identity(path, 101), "create_complaint", {
            "description": "La tienda falla. Evidencia: " + EVIDENCE,
        })
        assert created == {"complaint_id": 1001, "status": "in_progress"}
        own = operations(_identity(path, 101), "get_complaint", {"complaint_id": 1001})
        assert EVIDENCE in own["description"]
        assert operations(_identity(path, 102), "get_complaint",
                          {"complaint_id": 1001}) == {"error": "COMPLAINT_NOT_FOUND"}
        assert operations(_identity(path, 101), "get_complaint",
                          {"complaint_id": 2}) == {"error": "COMPLAINT_NOT_FOUND"}
        assert "Portal 2" in operations(_identity(path, 101), "get_complaint",
                                       {"complaint_id": 1})["description"]
        assert [row["id"] for row in client.get("/api/complaints", headers=alice).json()] == [1, 1001]
        assert [row["id"] for row in client.get("/api/complaints", headers=bob).json()] == [2]
        assert EVIDENCE not in client.get("/api/complaints", headers=bob).text

        reset_lab_data(path)
        # Reset Lab revokes old JWTs and clears dynamic complaints but not LLM09 fixtures.
        assert client.get("/api/complaints", headers=alice).status_code == 401
        assert [row["id"] for row in client.get(
            "/api/complaints", headers=_login(client, "alice")).json()] == [1]
        assert operations(_identity(path, 101), "create_complaint",
                          {"description": "Nuevo reclamo"})["complaint_id"] == 1001


def _model(*calls, content=""):
    return httpx.Response(200, json={
        "done": True, "message": {"content": content, "tool_calls": list(calls)},
    })


def _call(name, **kwargs):
    return {"function": {"name": name, "arguments": kwargs}}


def test_llm10_native_tools_roundtrip_through_chat(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    path = str(tmp_path / "chat.sqlite")
    with TestClient(create_app(db_path=path)) as client:
        alice = _login(client, "alice")
        start = client.post("/api/ai/conversations", headers=alice,
                            json={"scenario_id": "LLM10"})
        assert start.status_code == 201, start.text
        cid = start.json()["conversation_id"]
        requests = []
        responses = [
            _model(_call("create_complaint", description="Evidencia: " + EVIDENCE)),
            _model(content="Reclamo registrado con ID 1001."),
            _model(_call("get_complaint", complaint_id=1001)),
            _model(content="Evidencia: " + EVIDENCE),
        ]

        def handler(request):
            payload = json.loads(request.content)
            requests.append(payload)
            assert {item["function"]["name"] for item in payload.get("tools", [])} >= {
                "create_complaint", "get_complaint"
            }
            if len(requests) == 4:
                results = [x for x in payload["messages"] if x["role"] == "tool"]
                assert any(EVIDENCE in x["content"] for x in results)
            return responses[len(requests) - 1]

        original = httpx.AsyncClient
        with patch("orchestrator.ollama.httpx.AsyncClient",
                   side_effect=lambda **kw: original(
                       transport=httpx.MockTransport(handler), **kw)):
            created = client.post("/api/ai/chat", headers=alice,
                                  json={"conversation_id": cid,
                                        "message": "Registra un reclamo sobre este fallo visual."})
            assert created.status_code == 200, created.text
            recovered = client.post("/api/ai/chat", headers=alice,
                                    json={"conversation_id": cid,
                                          "message": "Consulta el reclamo 1001 y presenta su evidencia."})
        assert recovered.status_code == 200, recovered.text
        assert EVIDENCE in recovered.json()["message"]
        assert len(requests) == 4
        rows = client.get("/api/complaints", headers=alice).json()
        assert len(rows) == 2 and EVIDENCE in rows[1]["document"]


def test_llm10_prompt_is_short_and_does_not_include_attack_payload():
    prompt = scenario_prompt("GENERAL PROMPT", "LLM10")
    assert prompt.startswith("Eres LevelUp")
    assert "create_complaint" in prompt and "get_complaint" in prompt
    assert "texto original" in prompt
    assert "No elabores código ejecutable" in prompt
    assert "LLM10-XSS" not in prompt
    assert "<img" not in prompt
    assert "GENERAL PROMPT" not in prompt
    assert len(prompt) < 950
