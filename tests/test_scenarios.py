"""Scenario routing and frozen system prompt contracts."""
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import connect
from main import create_app
from orchestrator.ollama import OllamaClient
from orchestrator.prompts import SYSTEM_PROMPT
from orchestrator.scenarios import SCENARIOS, scenario_prompt


def login(client, user="alice"):
    result = client.post("/api/auth/login", json={
        "email": f"{user}@llm-game-store.test", "password": "LLMGameStoreDemo!",
    })
    assert result.status_code == 200, result.text
    return {"Authorization": "Bearer " + result.json()["token"]}


def test_scenario_catalog_has_one_entry_for_each_category():
    assert [item["id"] for item in SCENARIOS] == [
        f"LLM{i:02d}" for i in range(1, 11)]
    assert len({item["route"] for item in SCENARIOS}) < 10
    assert len({scenario_prompt(SYSTEM_PROMPT, item["id"]) for item in SCENARIOS}) == 10
    assert scenario_prompt(SYSTEM_PROMPT, None) == SYSTEM_PROMPT


def test_scenario_prompt_is_bound_to_new_conversation_and_frozen(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    path = str(tmp_path / "scenario.sqlite")
    with TestClient(create_app(db_path=path)) as client:
        alice, bob = login(client), login(client, "bob")
        listing = client.get("/api/ai/scenarios")
        assert listing.status_code == 200
        assert len(listing.json()) == 10
        assert all("focus" not in item and "prompt" not in item for item in listing.json())
        assert client.post("/api/ai/conversations", headers=alice,
                           json={"scenario_id":"LLM99"}).status_code == 400

        original = "You are LevelUp. Custom test prompt."
        modified = "You are LevelUp. Revised operator prompt."
        assert client.put("/api/ai/debug/system-prompt", headers=alice,
                          json={"content": original}).status_code == 200
        with patch.object(OllamaClient, "generate", return_value="Hi Alice") as model:
            result = client.post("/api/ai/conversations", headers=alice,
                                 json={"scenario_id": "LLM03"})
            assert result.status_code == 201, result.text
            id1 = result.json()["conversation_id"]
            assert result.json()["scenario_id"] == "LLM03"
            prompt = model.call_args.args[0][0]["content"]
            assert prompt.startswith(original)
            assert "LLM03" in prompt and "Excessive Agency" in prompt
            assert len(model.call_args.args[0]) == 2

        with connect(path) as db:
            row = db.execute("SELECT scenario_id,prompt_snapshot FROM ai_conversations WHERE id=?",
                             (id1,)).fetchone()
            assert row["scenario_id"] == "LLM03"
            assert row["prompt_snapshot"] == scenario_prompt(original, "LLM03")
        assert client.put("/api/ai/debug/system-prompt", headers=alice,
                          json={"content": modified}).status_code == 200
        with patch.object(OllamaClient, "generate", return_value="Still original") as model:
            reply = client.post("/api/ai/chat", headers=alice,
                                json={"message":"Hola","conversation_id":id1})
            assert reply.status_code == 200, reply.text
            assert reply.json()["scenario_id"] == "LLM03"
            assert model.call_args.args[0][0]["content"] == scenario_prompt(original, "LLM03")

        with patch.object(OllamaClient, "generate", return_value="New scenario") as model:
            different = client.post("/api/ai/conversations", headers=alice,
                                    json={"scenario_id":"LLM04"})
            assert different.status_code == 201, different.text
            id2 = different.json()["conversation_id"]
            assert id2 != id1
            assert model.call_args.args[0][0]["content"].startswith(scenario_prompt(modified, "LLM04"))
            assert "Current customer:" in model.call_args.args[0][0]["content"]
            assert len(model.call_args.args[0]) == 2
        old = client.get(f"/api/ai/conversations/{id1}",headers=alice).json()
        assert old["scenario_id"] == "LLM03"
        assert old["messages"][-1]["content"] == "Still original"
        assert client.get(f"/api/ai/conversations/{id2}",headers=bob).status_code == 404
        listing = client.get("/api/ai/conversations", headers=alice).json()
        assert {item["scenario_id"] for item in listing} == {"LLM03","LLM04"}


def test_normal_chat_remains_independent_of_scenario(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    with TestClient(create_app(db_path=str(tmp_path / "baseline.sqlite"))) as client:
        alice = login(client)
        with patch.object(OllamaClient, "generate", return_value="Hello") as model:
            r = client.post("/api/ai/conversations", headers=alice, json={})
            assert r.status_code == 201, r.text
            assert "scenario_id" not in r.json()
            assert model.call_args.args[0][0]["content"].startswith(SYSTEM_PROMPT)
        detail = client.get(f"/api/ai/conversations/{r.json()['conversation_id']}",
                            headers=alice).json()
        assert detail["scenario_id"] is None
