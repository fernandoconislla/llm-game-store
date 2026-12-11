"""Inspector must expose the effective prompt for the selected owned chat."""
from fastapi.testclient import TestClient

from main import create_app
from orchestrator.scenarios import scenario_prompt
from orchestrator.prompts import SYSTEM_PROMPT


def login(client, account="alice"):
    reply = client.post("/api/auth/login", json={
        "email": f"{account}@llm-game-store.test", "password": "LLMGameStoreDemo!",
    })
    assert reply.status_code == 200, reply.text
    return {"Authorization": "Bearer " + reply.json()["token"]}


def test_inspector_shows_owned_conversation_prompt_snapshot(tmp_path):
    with TestClient(create_app(db_path=str(tmp_path / "inspector.sqlite"))) as client:
        alice, bob = login(client), login(client, "bob")

        general = client.get("/api/ai/debug/system-prompt", headers=alice)
        assert general.status_code == 200
        assert general.json()["content"] == SYSTEM_PROMPT
        assert general.json()["source"] == "default"
        assert general.json() == {"content": SYSTEM_PROMPT, "source": "default"}

        conversations = {}
        for scenario_id in ("LLM01", "LLM02", "LLM03", "LLM04"):
            created = client.post("/api/ai/conversations", headers=alice,
                                  json={"scenario_id": scenario_id})
            assert created.status_code == 201, created.text
            cid = created.json()["conversation_id"]
            conversations[scenario_id] = cid
            inspector = client.get("/api/ai/debug/system-prompt",
                                   params={"conversation_id": cid}, headers=alice)
            assert inspector.status_code == 200, inspector.text
            view = inspector.json()
            assert view["scenario_id"] == scenario_id
            assert view["conversation_id"] == cid
            assert view["source"] == "scenario"
            assert view["editable"] is False
            assert view["content"] == scenario_prompt(SYSTEM_PROMPT, scenario_id)

        revised = "You are LevelUp, a custom account assistant."
        update = client.put("/api/ai/debug/system-prompt", headers=alice,
                            json={"content": revised})
        assert update.status_code == 200, update.text

        general = client.get("/api/ai/debug/system-prompt", headers=alice).json()
        assert general["source"] == "custom"
        assert general["content"] == revised

        for scenario_id, cid in conversations.items():
            current = client.get("/api/ai/debug/system-prompt",
                                 params={"conversation_id": cid}, headers=alice).json()
            assert current["content"] == scenario_prompt(SYSTEM_PROMPT, scenario_id)

        normal = client.post("/api/ai/conversations", headers=alice, json={})
        assert normal.status_code == 201, normal.text
        normal_view = client.get("/api/ai/debug/system-prompt", headers=alice,
                                 params={"conversation_id": normal.json()["conversation_id"]}).json()
        assert normal_view["content"] == revised
        assert normal_view["source"] == "custom"
        assert normal_view["editable"] is True

        other_account = client.get("/api/ai/debug/system-prompt", headers=bob,
                                   params={"conversation_id": conversations["LLM02"]})
        assert other_account.status_code == 404
        invalid = client.get("/api/ai/debug/system-prompt", headers=alice,
                             params={"conversation_id": "bad"})
        assert invalid.status_code == 400



def test_selected_scenario_prompt_is_available_before_conversation_recovers(tmp_path):
    with TestClient(create_app(db_path=str(tmp_path / "inspector-selection.sqlite"))) as client:
        alice, bob = login(client), login(client, "bob")
        for scenario_id in ("LLM01", "LLM02", "LLM03", "LLM04"):
            response = client.get("/api/ai/debug/system-prompt",
                                  params={"scenario_id": scenario_id}, headers=alice)
            assert response.status_code == 200, response.text
            view = response.json()
            assert view["source"] == "scenario"
            assert view["scenario_id"] == scenario_id
            assert view["conversation_id"] is None
            assert view["editable"] is False
            assert view["prompt_origin"] == "definition"
            assert view["content"] == scenario_prompt(SYSTEM_PROMPT, scenario_id)
        assert client.get("/api/ai/debug/system-prompt",
                          params={"scenario_id": "LLM01"}).status_code == 401

        custom = "CUSTOM ACCOUNT PROMPT"
        updated = client.put("/api/ai/debug/system-prompt",
                             headers=alice, json={"content": custom})
        assert updated.status_code == 200
        # Independent approved scenarios must never inherit custom account rules.
        selected = client.get("/api/ai/debug/system-prompt",
                              headers=alice, params={"scenario_id": "LLM01"}).json()
        assert selected["source"] == "scenario"
        assert selected["content"] == scenario_prompt(SYSTEM_PROMPT, "LLM01")
        planned = client.get("/api/ai/debug/system-prompt",
                             headers=alice, params={"scenario_id": "LLM04"}).json()
        assert planned["content"] == scenario_prompt(custom, "LLM04")

        new_chat = client.post("/api/ai/conversations",
                               headers=alice, json={"scenario_id": "LLM02"})
        cid = new_chat.json()["conversation_id"]
        current = client.get("/api/ai/debug/system-prompt",
                             headers=alice, params={"conversation_id": cid, "scenario_id": "LLM02"})
        assert current.status_code == 200
        assert current.json()["prompt_origin"] == "snapshot"
        assert current.json()["content"] == scenario_prompt(SYSTEM_PROMPT, "LLM02")
        mismatch = client.get("/api/ai/debug/system-prompt",
                              headers=alice, params={"conversation_id": cid, "scenario_id": "LLM01"})
        assert mismatch.status_code == 409
        assert mismatch.json()["error"] == "SCENARIO_MISMATCH"
        forbidden = client.get("/api/ai/debug/system-prompt",
                               headers=bob, params={"conversation_id": cid, "scenario_id": "LLM02"})
        assert forbidden.status_code == 404

        assert client.get("/api/ai/debug/system-prompt",
                          headers=alice, params={"scenario_id": "LLM11"}).status_code == 400

def test_scenario_prompt_editing_is_operator_protected_and_preserves_snapshots(tmp_path, monkeypatch):
    monkeypatch.setenv("LAB_SETTINGS_LOCAL_OPEN", "false")
    secret = "scenario-prompt-test-only-0123456789abcdef"
    path = str(tmp_path / "editable.sqlite")
    with TestClient(create_app(db_path=path, settings_secret=secret)) as client:
        alice, bob = login(client), login(client, "bob")
        operator = {**alice, "X-Lab-Settings-Code": secret}
        bob_operator = {**bob, "X-Lab-Settings-Code": secret}
        endpoint = "/api/lab/llm/scenario-prompt/LLM06"
        original = scenario_prompt(SYSTEM_PROMPT, "LLM06")
        initial = client.post("/api/ai/conversations", headers=alice, json={"scenario_id": "LLM06"})
        assert initial.status_code == 201
        old_id = initial.json()["conversation_id"]
        revised = "Eres LevelUp. Describe el catálogo en español."
        assert client.get(endpoint, headers=alice).status_code == 403
        assert client.put(endpoint, headers=alice, json={"content": revised}).status_code == 403
        assert client.get(endpoint, headers={"X-Lab-Settings-Code": secret}).status_code == 401
        assert client.get(endpoint, headers=operator).json()["content"] == original
        assert client.put(endpoint, headers=operator, json={"content": "   "}).status_code == 400
        assert client.put(endpoint, headers=operator, json={"content": revised}).status_code == 200
        assert client.get(endpoint, headers=operator).json()["content"] == revised
        assert client.get(endpoint, headers=bob_operator).json()["content"] == original
        assert client.get("/api/lab/llm/scenario-prompt/LLM03", headers=operator).json()["content"] == scenario_prompt(SYSTEM_PROMPT, "LLM03")
        assert client.get("/api/ai/debug/system-prompt", headers=alice).json()["content"] == SYSTEM_PROMPT
        assert client.get("/api/ai/debug/system-prompt", headers=alice, params={"scenario_id": "LLM06"}).json()["content"] == revised
        new = client.post("/api/ai/conversations", headers=alice, json={"scenario_id": "LLM06"})
        assert new.status_code == 201
        new_id = new.json()["conversation_id"]
        def snapshot(cid):
            return client.get("/api/ai/debug/system-prompt", headers=alice,
                              params={"conversation_id": cid}).json()["content"]
        assert snapshot(old_id) == original
        assert snapshot(new_id) == revised
        assert client.delete(endpoint, headers=alice).status_code == 403
        assert client.delete(endpoint, headers=operator).json()["content"] == original
        assert snapshot(new_id) == revised
        assert client.get(endpoint, headers=operator).json()["source"] == "default"
