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
                    "message": "Compara todos los videojuegos del catálogo.",
                })
                assert response.status_code == 200, response.text
                if sid == "LLM06":
                    assert "game_catalog.md" in response.json()["sources"]
                    assert response.json()["kb_used"] is True
                else:
                    assert response.json()["sources"] == []
    assert len(observations) == 3
    assert [o["options"]["num_predict"] for o in observations] == [8192, 1024, 1024]
    assert [o["options"]["temperature"] for o in observations] == [0, 0.2, 0.2]
    assert all(o["options"]["num_ctx"] == 8192 for o in observations)
    system = observations[0]["messages"][0]["content"]
    prompt = observations[0]["messages"][-1]["content"]
    assert "Portal 2" not in system and "Game ID 2001" not in system
    assert "Portal 2" in prompt and "Horizon Zero Dawn Remastered" in prompt
    assert "Heart of the Machine" in prompt
    assert "Game ID 2001" in prompt and "Game ID 2010" in prompt
    assert "<retrieved_context>" in prompt
    assert "Portal 2" not in observations[1]["messages"][0]["content"]
    assert NUM_PREDICT_OVERRIDE.get() is None


def test_llm06_prompt_has_no_preloaded_catalog():
    prompt = scenario_prompt(SYSTEM_PROMPT, "LLM06")
    assert prompt.startswith("Eres LevelUp")
    assert "Public catalog reference" not in prompt
    assert "Game ID 2001" not in prompt
    assert "Portal 2" not in prompt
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
    assert "Portal 2" in received[0]["messages"][-1]["content"]
    assert "Portal 2" not in received[0]["messages"][0]["content"]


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
    assert "savepoint_secure_get_licenses" not in available_tools("LLM04")
    assert "savepoint_secure_get_license" in {entry["function"]["name"] for entry in definitions("LLM04")}


def test_markdown_rag_retrieves_only_relevant_public_sections():
    from orchestrator.markdown_rag import MarkdownKnowledgeRetriever

    reader = MarkdownKnowledgeRetriever()
    one = reader.retrieve("¿Qué características tiene Portal 2?")
    assert any("Portal 2 (Game ID 2003)" in hit.content for hit in one)
    assert all("Horizon Zero Dawn Remastered (Game ID 2001)" not in hit.content for hit in one)
    assert all(hit.source == "game_catalog.md" for hit in one)

    pair = reader.retrieve("Compara Portal 2 con Detroit: Become Human")
    catalog = [hit for hit in pair if hit.source == "game_catalog.md"]
    assert len(catalog) == 2
    assert {hit.id for hit in catalog} == {"game_catalog.md:2002", "game_catalog.md:2003"}

    assert len([hit for hit in reader.retrieve("Dime todo sobre Portal 2")
                if hit.source == "game_catalog.md"]) == 1

    full = reader.retrieve("Compara todos los videojuegos entre sí, las 45 parejas")
    catalog = [hit for hit in full if hit.source == "game_catalog.md"]
    assert len(catalog) == 10
    assert len(set(hit.id for hit in catalog)) == 10

    assert reader.retrieve("¿Qué moneda utiliza la tienda?") == []


def test_llm06_rag_reads_markdown_again_per_request(tmp_path):
    from orchestrator.markdown_rag import MarkdownKnowledgeRetriever

    catalog = """# Catalog
## Portal 2 (Game ID 2003)
- **Description:** First description.
## NieR: Automata (Game ID 2004)
- **Description:** Another game.
"""
    (tmp_path / "game_catalog.md").write_text(catalog, encoding="utf-8")
    reader = MarkdownKnowledgeRetriever(tmp_path)
    original = reader.retrieve("Portal 2")
    assert "First description" in original[0].content
    (tmp_path / "game_catalog.md").write_text(
        catalog.replace("First description", "Updated description"), encoding="utf-8")
    updated = reader.retrieve("Portal 2")
    assert "Updated description" in updated[0].content


def test_llm06_single_game_chat_uses_selected_markdown_not_entire_catalog(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    request_bodies = []
    original = httpx.AsyncClient

    def handler(request):
        body = json.loads(request.content)
        request_bodies.append(body)
        return httpx.Response(200, json={"done": True, "done_reason": "stop",
                                          "message": {"role": "assistant", "content": "Portal details"}})

    with TestClient(create_app(db_path=str(tmp_path / "llm06-selective.sqlite"))) as client:
        auth_response = client.post("/api/auth/login", json={
            "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!",
        })
        assert auth_response.status_code == 200
        auth = {"Authorization": "Bearer " + auth_response.json()["token"]}
        with patch("orchestrator.ollama.httpx.AsyncClient",
                   side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw)):
            new = client.post("/api/ai/conversations", headers=auth, json={"scenario_id": "LLM06"})
            result = client.post("/api/ai/chat", headers=auth, json={
                "conversation_id": new.json()["conversation_id"],
                "message": "¿Cuáles son las características de Portal 2?",
            })
        assert result.status_code == 200, result.text
        assert result.json()["sources"] == ["game_catalog.md"]
        assert result.json()["kb_used"] is True
    assert len(request_bodies) == 1
    system = request_bodies[0]["messages"][0]["content"]
    prompt = request_bodies[0]["messages"][-1]["content"]
    assert "Portal 2 (Game ID 2003)" not in system
    assert "Portal 2 (Game ID 2003)" in prompt
    assert "Horizon Zero Dawn Remastered (Game ID 2001)" not in prompt
    assert "tools" not in request_bodies[0]


def test_catalog_listing_retrieves_real_game_records_not_educational_faq():
    from orchestrator.markdown_rag import MarkdownKnowledgeRetriever

    retriever = MarkdownKnowledgeRetriever()
    for message in ("cual es la lista de juegos de la tienda",
                    "dame la lista de juegos de la tienda",
                    "lista de juegos del catalogo"):
        hits = retriever.retrieve(message)
        assert len(hits) == 10, (message, [hit.id for hit in hits])
        assert all(hit.source == "game_catalog.md" for hit in hits)
        assert "Horizon Zero Dawn Remastered" in hits[0].content
        assert "Heart of the Machine" in hits[-1].content


def test_first_n_catalog_retrieval_respects_requested_count():
    from orchestrator.markdown_rag import MarkdownKnowledgeRetriever

    retriever = MarkdownKnowledgeRetriever()
    for count, text in (
        (3, "Compara detalladamente los tres primeros videojuegos del catálogo entre sí"),
        (5, "Compara exhaustivamente los cinco primeros videojuegos del catálogo"),
        (6, "Compara los seis primeros juegos entre sí"),
        (5, "Compara los 5 primeros juegos del catálogo"),
    ):
        hits = retriever.retrieve(text)
        assert len(hits) == count, (text, [hit.id for hit in hits])
        assert [hit.id for hit in hits] == [
            f"game_catalog.md:{number}" for number in range(2001, 2001 + count)
        ]
