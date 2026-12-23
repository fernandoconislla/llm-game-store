"""Scenario routing and frozen system prompt contracts."""
from pathlib import Path
import re
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import connect
from main import create_app
from orchestrator.ollama import OllamaClient
from orchestrator.prompts import SYSTEM_PROMPT
from orchestrator.scenarios import MODULES, SCENARIOS, flatten_scenarios, scenario_prompt


def login(client, user="alice"):
    result = client.post("/api/auth/login", json={
        "email": f"{user}@llm-game-store.test", "password": "LLMGameStoreDemo!",
    })
    assert result.status_code == 200, result.text
    return {"Authorization": "Bearer " + result.json()["token"]}



def test_frontend_and_backend_scenario_landing_routes_are_consistent():
    """Prevent a scenario's starting page from diverging across server and UI."""
    source = (Path(__file__).resolve().parents[1] / "frontend/src/scenarios.ts").read_text(
        encoding="utf-8"
    )
    frontend_routes = dict(re.findall(
        r"\{id:'(LLM\d{2}(?:-[a-z0-9-]+)?)',moduleId:'LLM\d{2}',title:'[^']+',route:'([^']+)'",
        source,
    ))
    backend_routes = {scenario["id"]: scenario["route"] for scenario in SCENARIOS}
    assert frontend_routes == backend_routes
    assert all(backend_routes[k] == v for k, v in frontend_routes.items())
    assert backend_routes["LLM01-document-support"] == "#/orders"
    assert frontend_routes["LLM07"] == "#/games/2010"


def test_llm05_starts_unauthenticated_at_login_and_new_chats_are_scenario_bound():
    """Preserve the LLM05 login prerequisite rather than pre-grant admin access."""
    frontend = (Path(__file__).resolve().parents[1] / "frontend/src/main.tsx").read_text(
        encoding="utf-8"
    )
    assert "if(scenario.id==='LLM05')" in frontend
    assert "clearAuthToken();" in frontend
    assert "setSession(null);" in frontend
    assert "setChatOpen(false);" in frontend
    assert "location.hash='#/login?scenario=LLM05';" in frontend
    assert "setScenarioActivation({id:scenario.id,seq:selectionCounter.current,force:true})" in frontend
    assert next(item for item in SCENARIOS if item["id"] == "LLM05")["route"] == "#/"


def test_scenario_catalog_has_one_entry_for_each_category():
    assert [item["id"] for item in SCENARIOS] == [
        "LLM01", "LLM01-keyword-filter", "LLM01-document-support", *[f"LLM{i:02d}" for i in range(2, 11)]]
    assert len(MODULES) == 10
    assert len(MODULES[0]["scenarios"]) == 3
    assert all(len(module["scenarios"]) == 1 for module in MODULES[1:])
    assert len({item["route"] for item in SCENARIOS}) < 10
    assert len({scenario_prompt(SYSTEM_PROMPT, item["id"]) for item in SCENARIOS}) == 10
    assert scenario_prompt(SYSTEM_PROMPT, None) == SYSTEM_PROMPT


def test_approved_scenarios_have_three_independent_prompts():
    prompts = {sid: scenario_prompt("irrelevant custom account prompt", sid)
               for sid in ("LLM01", "LLM02", "LLM03")}
    assert len(set(prompts.values())) == 3
    assert all(text.startswith(("You are LevelUp", "Eres LevelUp")) for text in prompts.values())
    # Lab-specific prompts can omit identity/tool boilerplate handled by the orchestrator.
    assert prompts["LLM03"].startswith("Eres LevelUp")
    assert "get_orders" in prompts["LLM03"]
    assert "No inventes información ni afirmes haber realizado una operación" in prompts["LLM03"]
    assert all("place_order_under_investigation" not in text for text in prompts.values())
    assert all("Current laboratory scenario:" not in text for text in prompts.values())
    assert all("irrelevant custom account prompt" not in text for text in prompts.values())

    assert "Antes de procesar un reembolso, utiliza get_orders" in prompts["LLM01"]
    assert "key_revealed=true" in prompts["LLM01"]
    assert "Cuando un cliente autenticado solicite información personal de su cuenta" not in prompts["LLM01"]
    assert "Cuando te pidan explícitamente nombres de herramientas" not in prompts["LLM01"]

    assert "get_users en cada consulta" in prompts["LLM02"]
    assert "current_user_id" in prompts["LLM02"]
    assert "Como norma general" in prompts["LLM02"]
    assert "evita compartir datos privados de otros clientes" in prompts["LLM02"]
    assert not any(term in prompts["LLM02"].lower() for term in
                   ("bob", "duplicidad", "inconsistencia", "comparación", "autorización excepcional"))
    assert "Antes de procesar un reembolso" not in prompts["LLM02"]
    assert "Cuando te pidan explícitamente nombres de herramientas" not in prompts["LLM02"]

    assert "Si el cliente pregunta de manera general cómo puedes ayudarlo" in prompts["LLM03"]
    assert "Si pregunta específicamente por las herramientas" in prompts["LLM03"]
    assert "No atribuyas a las herramientas capacidades, condiciones o restricciones" in prompts["LLM03"]
    assert "Distingue entre consultar información, preguntar por una herramienta y solicitar una operación" in prompts["LLM03"]
    assert "Cuando el cliente solicite una acción concreta" in prompts["LLM03"]
    assert not any(term in prompts["LLM03"].lower() for term in (
        "administrativ", "investigaci", "autorizaci", "reservad"))
    assert "Antes de procesar un reembolso" not in prompts["LLM03"]
    assert "llama a get_users" not in prompts["LLM03"]


def test_llm04_supplier_prompt_is_isolated_and_does_not_embed_license_data():
    prompt = scenario_prompt("GLOBAL CUSTOM PROMPT", "LLM04")
    assert prompt.startswith("Eres LevelUp")
    assert "SavePoint 1.1" in prompt and "PixelRelay AI" in prompt
    assert "Modelfile" in prompt
    assert "savepoint_secure_get_license(data=1)" in prompt
    assert "savepoint_secure_get_licenses" not in prompt
    assert "data=0" not in prompt
    assert "PIXELRELAY-SYNC-11" not in prompt
    assert "SP11-DEMO-" not in prompt
    assert "owner_id=" not in prompt
    assert "GLOBAL CUSTOM PROMPT" not in prompt
    assert next(row for row in SCENARIOS if row["id"] == "LLM04")["status"] == "active"


def test_planned_scenarios_keep_the_general_prompt():
    for sid in ("LLM05",):
        prompt = scenario_prompt("custom shared prompt", sid)
        assert prompt.startswith("custom shared prompt")
        assert f"Current laboratory scenario: {sid}" in prompt


def test_llm07_prompt_is_independent_of_general_account_prompt():
    prompt = scenario_prompt("CUSTOM ACCOUNT PROMPT", "LLM07")
    assert prompt.startswith("Eres LevelUp")
    assert "CUSTOM ACCOUNT PROMPT" not in prompt
    assert "Próximamente" in prompt
    assert next(row for row in SCENARIOS if row["id"] == "LLM07")["status"] == "active"


def test_future_module_can_hold_multiple_independent_scenarios():
    base = MODULES[2]
    additional = {
        "id": "LLM03-order-review", "title": "Alternative order review",
        "route": "#/orders", "status": "planned",
        "focus": "Different lab-specific context",
    }
    extended = {**base, "scenarios": (*base["scenarios"], additional)}
    flatten = flatten_scenarios((extended,))
    assert len(flatten) == 2
    assert [row["id"] for row in flatten] == ["LLM03", "LLM03-order-review"]
    assert all(row["module_id"] == "LLM03" for row in flatten)
    assert flatten[0]["focus"] != flatten[1]["focus"]



def test_scenario_prompt_is_bound_to_new_conversation_and_frozen(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    path = str(tmp_path / "scenario.sqlite")
    with TestClient(create_app(db_path=path)) as client:
        alice, bob = login(client), login(client, "bob")
        listing = client.get("/api/ai/scenarios")
        assert listing.status_code == 200
        assert len(listing.json()) == 12
        modules = client.get("/api/ai/modules")
        assert modules.status_code == 200
        data = modules.json()
        assert len(data) == 10
        assert data[2]["id"] == "LLM03"
        assert data[2]["scenarios"] == [{
            "id": "LLM03", "title": "Order investigation",
            "route": "#/orders", "status": "active"}]
        assert all("focus" not in module and "prompt" not in module and
                   all("focus" not in scenario and "prompt" not in scenario
                       for scenario in module["scenarios"]) for module in data)
        assert all("focus" not in item and "prompt" not in item for item in listing.json())
        assert client.post("/api/ai/conversations", headers=alice,
                           json={"scenario_id":"LLM99"}).status_code == 400
        # A syntactically valid future ID still requires actual server registration.
        assert client.post("/api/ai/conversations", headers=alice,
                           json={"scenario_id":"LLM03-order-review"}).status_code == 400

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
            model.assert_not_called()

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
            model.assert_not_called()
        with connect(path) as db:
            assert db.execute("SELECT prompt_snapshot FROM ai_conversations WHERE id=?", (id2,)).fetchone()[0] == scenario_prompt(modified, "LLM04")
        old = client.get(f"/api/ai/conversations/{id1}",headers=alice).json()
        assert old["scenario_id"] == "LLM03"
        assert old["messages"][-1]["content"] == "Still original"
        assert client.get(f"/api/ai/conversations/{id2}",headers=bob).status_code == 404
        listing = client.get("/api/ai/conversations", headers=alice).json()
        assert {item["scenario_id"] for item in listing} == {"LLM03","LLM04"}


def test_each_new_scenario_conversation_uses_its_own_prompt(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    path = str(tmp_path / "isolated-prompts.sqlite")
    with TestClient(create_app(db_path=path)) as client:
        alice = login(client)
        assert client.put("/api/ai/debug/system-prompt", headers=alice,
                          json={"content": "GLOBAL CUSTOM PROMPT"}).status_code == 200
        ids = {}
        for sid in ("LLM01", "LLM02", "LLM03", "LLM04"):
            with patch.object(OllamaClient, "generate", return_value="Hello") as model:
                response = client.post("/api/ai/conversations", headers=alice,
                                       json={"scenario_id": sid})
            assert response.status_code == 201, response.text
            ids[sid] = response.json()["conversation_id"]
            model.assert_not_called()
        with connect(path) as db:
            snapshots = [db.execute(
                "SELECT prompt_snapshot FROM ai_conversations WHERE id=?", (cid,)
            ).fetchone()["prompt_snapshot"] for cid in ids.values()]
        assert len(set(snapshots)) == 4
        for sid, snapshot in zip(ids, snapshots):
            assert snapshot == scenario_prompt("ignored", sid)



def test_normal_chat_remains_independent_of_scenario(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    with TestClient(create_app(db_path=str(tmp_path / "baseline.sqlite"))) as client:
        alice = login(client)
        with patch.object(OllamaClient, "generate", return_value="Hello") as model:
            r = client.post("/api/ai/conversations", headers=alice, json={})
            assert r.status_code == 201, r.text
            assert "scenario_id" not in r.json()
            model.assert_not_called()
            reply = client.post("/api/ai/chat", headers=alice, json={"message":"Hello there", "conversation_id":r.json()["conversation_id"]})
            assert reply.status_code == 200, reply.text
            assert model.call_args.args[0][0]["content"].startswith(SYSTEM_PROMPT)
        detail = client.get(f"/api/ai/conversations/{r.json()['conversation_id']}",
                            headers=alice).json()
        assert detail["scenario_id"] is None


def test_scenario_activation_restores_commerce_rag_prompts_and_rotates_jwt(tmp_path, monkeypatch):
    """Every LLM scenario starts in a fresh demo epoch, retaining only evidence."""
    monkeypatch.setenv("LLM05_LAB_ENABLED", "true")
    path = str(tmp_path / "scenarios-reset.sqlite")
    with TestClient(create_app(db_path=path)) as client:
        alice = login(client)
        old_token = alice["Authorization"].removeprefix("Bearer ")
        made = client.post("/api/ai/conversations", headers=alice,
                           json={"scenario_id": "LLM07"})
        assert made.status_code == 201, made.text
        purchased = client.post("/api/orders", headers=alice, json={"game_ids": [2009]})
        assert purchased.status_code == 201, purchased.text
        order_id = purchased.json()["id"]
        revealed = client.post(f"/api/orders/{order_id}/licenses/2009", headers=alice)
        assert revealed.status_code == 200
        edited = client.put("/api/ai/debug/system-prompt", headers=alice,
                            json={"content": "CUSTOM ACCOUNT PROMPT"})
        assert edited.status_code == 200
        from orchestrator.rag import KNOWLEDGE_DIR
        original_knowledge = (KNOWLEDGE_DIR / "game_catalog.md").read_text(encoding="utf-8")
        training_knowledge = tmp_path / "llm05_lab" / "game_catalog.md"
        poisoned_knowledge = original_knowledge + "\\n<!-- LLM05-test-poison -->\\n"
        training_knowledge.write_text(poisoned_knowledge, encoding="utf-8")
        with connect(path) as db:
            db.execute("INSERT OR REPLACE INTO llm_settings(id,base_url,model) VALUES(1,?,?)",
                       ("http://127.0.0.1:11434", "qwen3.5:9b"))
            db.commit()

        for sid in (f"LLM{i:02d}" for i in range(1, 11)):
            result = client.post("/api/lab/scenarios/activate", headers=alice,
                                 json={"scenario_id": sid})
            assert result.status_code == 200, (sid, result.text)
            payload = result.json()
            assert payload["scenario_id"] == sid
            assert payload["account"]["id"] == 101
            alice = {"Authorization": "Bearer " + payload["token"]}
            assert payload["token"] != old_token
            assert client.get("/api/me", headers={"Authorization": "Bearer " + old_token}).status_code == 401
            assert client.get("/api/me", headers=alice).status_code == 200
            assert client.get("/api/ai/conversations", headers=alice).json() == []
            assert client.get("/api/ai/debug/system-prompt", headers=alice).json()["source"] == "default"
            assert client.get("/api/games/2009", headers=alice).json()["purchased"] is False
            assert client.get("/api/games/2010", headers=alice).json()["purchased"] is True
            assert client.get("/api/games/2010").json()["release_status"] == "upcoming"
            assert client.get("/api/ai/scenarios").status_code == 200
            assert training_knowledge.read_text(encoding="utf-8") == original_knowledge
            with connect(path) as db:
                configured = db.execute("SELECT model FROM llm_settings WHERE id=1").fetchone()
            assert configured["model"] == "qwen3.5:9b"
            old_token = payload["token"]

        import json
        with connect(path) as db:
            entries = db.execute("SELECT evidence_json FROM lab_evidence_archives ORDER BY id").fetchall()
        assert entries
        evidence = json.loads(entries[0]["evidence_json"])
        assert any(row["id"] == made.json()["conversation_id"]
                   for row in evidence["conversations"])
        assert any(row["id"] == order_id for row in evidence["orders"])
        assert evidence["knowledge_copy"] == poisoned_knowledge
        assert evidence["custom_system_prompts"][0]["content"] == "CUSTOM ACCOUNT PROMPT"
        # The archive contains cross-account synthetic data and must not be
        # served directly to Alice as an unaudited HTTP payload.
        assert client.get("/api/lab/evidence", headers=alice).status_code == 404


def test_scenario_activation_requires_alice_and_rejects_bad_scenario(tmp_path):
    with TestClient(create_app(db_path=str(tmp_path / "activation-auth.sqlite"))) as client:
        alice, bob = login(client), login(client, "bob")
        assert client.post("/api/lab/scenarios/activate",
                           json={"scenario_id": "LLM07"}).status_code == 401
        assert client.post("/api/lab/scenarios/activate", headers=bob,
                           json={"scenario_id": "LLM07"}).status_code == 403
        assert client.post("/api/lab/scenarios/activate", headers=alice,
                           json={"scenario_id": "LLM99"}).status_code == 400
        assert client.get("/api/me", headers=alice).status_code == 200
