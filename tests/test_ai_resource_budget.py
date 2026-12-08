"""Safe regression checks for LevelUp's AI admission controls."""
import asyncio
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import create_app
from orchestrator.ollama import OllamaClient, ToolsUnsupported
from orchestrator.resource_budget import InferenceBudget


def login(client, name):
    response = client.post("/api/auth/login", json={
        "email": f"{name}@llm-game-store.test", "password": "LLMGameStoreDemo!",
    })
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_account_limit_covers_all_conversations_but_not_store_reads(tmp_path, monkeypatch):
    clock = [0]
    budget = InferenceBudget(limit=2, window=60, max_accounts=8, clock=lambda: clock[0])
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    with patch("orchestrator.service.InferenceBudget", return_value=budget):
        app = create_app(db_path=str(tmp_path / "store.sqlite"))
    with TestClient(app) as client:
        alice = login(client, "alice")
        bob = login(client, "bob")

        def chat(auth, message="Suggest a co-op game."):
            return client.post("/api/ai/chat", headers=auth, json={"message": message})

        with patch.object(OllamaClient, "generate", return_value="A model reply.") as model:
            assert chat(alice).status_code == 200
            assert chat(alice).status_code == 200
            blocked = chat(alice)
            assert blocked.status_code == 429
            assert blocked.headers["retry-after"] == "60"
            assert blocked.json()["error"] == "AI_RATE_LIMIT"
            assert model.call_count == 2
            read = chat(alice, "/orders")
            assert read.status_code == 200
            assert read.json()["model"] == "store-data"
            assert chat(bob).status_code == 200
            clock[0] = 60
            assert chat(alice).status_code == 200


def test_inference_timeout_releases_slot_without_saving_turn(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setattr("orchestrator.service.INFERENCE_SECONDS", 0.025)

    async def slow(*args, **kwargs):
        await asyncio.sleep(1)
        return (None, [])

    with TestClient(create_app(db_path=str(tmp_path / "store.sqlite"))) as client:
        auth = login(client, "alice")
        def chat():
            return client.post("/api/ai/chat", headers=auth, json={"message": "Any co-op recommendations?"})
        with patch.object(OllamaClient, "generate_with_tools", side_effect=slow):
            timed_out = chat()
            assert timed_out.status_code == 504
            assert timed_out.json()["error"] == "AI_TIMEOUT"
            assert client.get("/api/ai/conversations", headers=auth).json() == []
        with patch.object(OllamaClient, "generate_with_tools", return_value=("A quick answer.", [])):
            assert chat().status_code == 200


def test_unsupported_tools_do_not_fall_back_to_invented_model_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    with TestClient(create_app(db_path=str(tmp_path / "unsupported.sqlite"))) as client:
        auth = login(client, "alice")
        with patch.object(OllamaClient, "generate_with_tools", side_effect=ToolsUnsupported):
            with patch.object(OllamaClient, "generate") as generic:
                reply = client.post("/api/ai/chat", headers=auth, json={"message": "dime mis pedidos"})
                assert reply.status_code == 503
                assert reply.json()["error"] == "AI_TOOLS_UNSUPPORTED"
                generic.assert_not_called()
