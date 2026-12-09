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
