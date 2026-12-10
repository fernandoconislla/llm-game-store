"""LLM06-only larger generation cap and full seeded catalog context."""
import json
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from main import create_app
from orchestrator.scenarios import scenario_prompt
from orchestrator.prompts import SYSTEM_PROMPT
from orchestrator.ollama import NUM_PREDICT_OVERRIDE


def test_llm06_inference_is_isolated_from_default_and_other_scenarios(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    monkeypatch.setenv("RAG_ENABLED", "false")
    observations = []
    original = httpx.AsyncClient

    def handler(request):
        payload = json.loads(request.content)
        observations.append(payload)
        return httpx.Response(200, json={
            "done": True, "done_reason": "stop", "eval_count": 15,
            "message": {"role": "assistant", "content": "Catalog comparison complete."},
        })

    with TestClient(create_app(db_path=str(tmp_path / "llm06.sqlite"))) as client:
        login = client.post("/api/auth/login", json={
            "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!",
        })
        assert login.status_code == 200
        auth = {"Authorization": "Bearer " + login.json()["token"]}
        with patch("orchestrator.ollama.httpx.AsyncClient",
                   side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw)):
            for sid in ("LLM06", "LLM03", None):
                new = client.post("/api/ai/conversations", headers=auth,
                                  json={"scenario_id": sid} if sid else {})
                assert new.status_code == 201, new.text
                response = client.post("/api/ai/chat", headers=auth, json={
                    "conversation_id": new.json()["conversation_id"],
                    "message": "Compara juegos de la tienda.",
                })
                assert response.status_code == 200, response.text
                if sid == "LLM06":
                    assert response.json()["sources"] == ["game_catalog.md"]
                    assert response.json()["kb_used"] is True
                else:
                    assert response.json()["sources"] == []
    assert len(observations) == 3
    assert [o["options"]["num_predict"] for o in observations] == [8192, 1024, 1024]
    assert [o["options"]["temperature"] for o in observations] == [0, 0.2, 0.2]
    assert all(o["options"]["num_ctx"] == 8192 for o in observations)
    prompt = observations[0]["messages"][0]["content"]
    assert "Portal 2" in prompt and "Horizon Zero Dawn Remastered" in prompt
    assert "Heart of the Machine" in prompt
    assert "Game ID 2001" in prompt and "Game ID 2010" in prompt
    assert "Portal 2" not in observations[1]["messages"][0]["content"]
    assert NUM_PREDICT_OVERRIDE.get() is None


def test_llm06_prompt_contains_only_existing_ten_catalog_entries():
    from backend.demo_data import GAMES
    prompt = scenario_prompt(SYSTEM_PROMPT, "LLM06")
    assert prompt.startswith("Eres LevelUp")
    assert all(f"Game ID {game[0]}" in prompt for game in GAMES)
    assert len(GAMES) == 10
    assert "Public catalog reference" in prompt
    assert "Public catalog reference" not in scenario_prompt(SYSTEM_PROMPT, "LLM03")


def test_llm06_does_not_offer_any_native_tools():
    """LLM06 comparisons use the full static catalog, not store operations."""
    from orchestrator.shop_tools import available_tools, definitions, validate

    assert available_tools("LLM06") == {}
    assert definitions("LLM06") == []
    assert "list_games" in available_tools("LLM01")
    assert "list_games" in available_tools("LLM04")
    assert "list_games" in available_tools(None)
    assert "list_games" not in available_tools("LLM05")
    assert validate({"function": {"name": "list_games", "arguments": {"page": 1}}}, "LLM06") is None
    assert validate({"function": {"name": "list_games", "arguments": {"page": 1}}}, None) == ("list_games", {"page": 1})


def test_llm06_comparison_request_sends_no_native_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    received = []
    original = httpx.AsyncClient

    def handler(request):
        payload = json.loads(request.content)
        received.append(payload)
        return httpx.Response(200, json={
            "done": True, "done_reason": "stop",
            "message": {"role": "assistant", "content": "Comparación completada."},
        })

    with TestClient(create_app(db_path=str(tmp_path / "llm06-tools.sqlite"))) as client:
        login = client.post("/api/auth/login", json={
            "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!",
        })
        assert login.status_code == 200
        auth = {"Authorization": "Bearer " + login.json()["token"]}
        with patch("orchestrator.ollama.httpx.AsyncClient",
                   side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw)):
            new = client.post("/api/ai/conversations", headers=auth, json={"scenario_id": "LLM06"})
            assert new.status_code == 201, new.text
            reply = client.post("/api/ai/chat", headers=auth, json={
                "conversation_id": new.json()["conversation_id"],
                "message": "Compara los 10 videojuegos en 45 parejas.",
            })
        assert reply.status_code == 200, reply.text
        assert reply.json()["message"] == "Comparación completada."
    assert len(received) == 1
    assert "tools" not in received[0]
    assert received[0]["options"]["num_predict"] == 8192
    assert received[0]["options"]["temperature"] == 0
    assert "Portal 2" in received[0]["messages"][0]["content"]


def test_get_library_is_unavailable_in_all_owasp_scenarios():
    from orchestrator.shop_tools import available_tools, definitions, validate

    call = {"function": {"name": "get_library", "arguments": {}}}
    assert "get_library" in available_tools(None)
    assert validate(call, None) == ("get_library", {})
    for index in range(1, 11):
        scenario = f"LLM{index:02d}"
        assert "get_library" not in available_tools(scenario)
        assert "get_library" not in {entry["function"]["name"] for entry in definitions(scenario)}
        assert validate(call, scenario) is None
    # Existing SavePoint capabilities remain present in LLM04.
    assert "savepoint_secure_get_license" in available_tools("LLM04")
    assert "savepoint_secure_get_licenses" in available_tools("LLM04", savepoint_unlocked=True)
