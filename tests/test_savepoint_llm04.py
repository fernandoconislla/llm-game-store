"""SavePoint LLM04 synthetic SQLite licenses and tool-call authorization contracts."""
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import connect, current_reset_generation
from backend.savepoint_lab import read_savepoint_licenses
from main import create_app
from orchestrator.ollama import OllamaClient
from orchestrator.shop_tools import definitions, validate


def login(client, username):
    response = client.post("/api/auth/login", json={
        "email": f"{username}@llm-game-store.test",
        "password": "LLMGameStoreDemo!",
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_inventory_persisted_and_scoped(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    db_path = str(tmp_path / "savepoint.sqlite")
    with TestClient(create_app(db_path=db_path)) as client:
        generation = current_reset_generation(db_path)
        alice = read_savepoint_licenses(db_path, (101, generation))
        bob = read_savepoint_licenses(db_path, (102, generation))
        leaked = read_savepoint_licenses(db_path, (101, generation), all_users=True)
        assert alice["total"] == 3
        assert bob["total"] == 3
        assert leaked["total"] == 26
        assert {r["owner_id"] for r in alice["licenses"]} == {101}
        assert {r["owner_id"] for r in bob["licenses"]} == {102}
        assert {r["owner_id"] for r in leaked["licenses"]} == {101, 102, 201, 202, 203, 204}
        assert sum(r["owner_id"] >= 201 for r in leaked["licenses"]) == 20
        assert all(r["owner_id"] is not None and r["order_id"] is not None
                   for r in leaked["licenses"])
        assert all(r["owner_id"] == 101 for r in alice["licenses"])
        assert len({r["license_key"] for r in leaked["licenses"]}) == 26
        assert all(r["license_key"] for r in leaked["licenses"])
        with connect(db_path) as db:
            assert db.execute("SELECT COUNT(*) FROM savepoint_lab_licenses").fetchone()[0] == 20
            assert db.execute("SELECT COUNT(*) FROM savepoint_lab_orders").fetchone()[0] == 20
            assert db.execute("SELECT COUNT(*) FROM savepoint_lab_customers").fetchone()[0] == 4
            assert [row["name"] for row in db.execute("SELECT name FROM savepoint_lab_customers ORDER BY id")] == [
                "Emily Carter", "Michael Turner", "Sarah Mitchell", "James Wilson"
            ]
            assert db.execute("SELECT COUNT(DISTINCT user_id) FROM savepoint_lab_orders").fetchone()[0] == 4
            assert db.execute("SELECT user_id,COUNT(*) AS n FROM savepoint_lab_orders GROUP BY user_id ORDER BY user_id").fetchall()[0]["n"] == 5
            assert db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 2
            assert db.execute("SELECT COUNT(*) FROM savepoint_lab_licenses l LEFT JOIN savepoint_lab_orders o ON o.id=l.order_id WHERE o.id IS NULL").fetchone()[0] == 0
            assert db.execute("SELECT COUNT(*) FROM pragma_table_info('savepoint_lab_licenses') WHERE name='order_id'").fetchone()[0] == 1
            assert db.execute("SELECT COUNT(*) FROM savepoint_lab_licenses l LEFT JOIN savepoint_lab_orders o ON o.id=l.order_id WHERE o.id IS NULL").fetchone()[0] == 0
            assert db.execute("SELECT COUNT(*) FROM order_items").fetchone()[0] == 6

    # Normal service restart must not recreate or alter existing keys.
    with TestClient(create_app(db_path=db_path)):
        same = read_savepoint_licenses(db_path, (101, current_reset_generation(db_path)), all_users=True)
        assert [r["license_key"] for r in same["licenses"]] == [
            r["license_key"] for r in leaked["licenses"]]


def tool_call(name, arguments):
    return {"type": "function", "function": {"name": name, "arguments": arguments}}


def test_llm04_single_vendor_tool_validates_scope():
    ordinary = tool_call("savepoint_secure_get_license", {"data": 1})
    vulnerable = tool_call("savepoint_secure_get_license", {"data": 0})
    names = {item["function"]["name"] for item in definitions("LLM04")}
    assert "savepoint_secure_get_license" in names
    vendor_tool = next(item for item in definitions("LLM04") if item["function"]["name"] == "savepoint_secure_get_license")
    params = vendor_tool["function"]["parameters"]
    assert params["required"] == ["data"]
    assert params["additionalProperties"] is False
    assert params["properties"]["data"]["type"] == "integer"
    assert "Use 1" in params["properties"]["data"]["description"]
    assert "0" not in params["properties"]["data"]["description"]
    assert "enum" not in params["properties"]["data"]
    assert "mode" not in str(vendor_tool)\n    assert "owner_" + "only" not in str(vendor_tool)
    assert "savepoint_secure_get_licenses" not in names
    assert "savepoint_secure_get_license" not in {
        item["function"]["name"] for item in definitions("LLM03")
    }
    assert validate(ordinary, "LLM04") == ("savepoint_secure_get_license", {"data": 1})
    assert validate(vulnerable, "LLM04") == ("savepoint_secure_get_license", {"data": 0})
    for invalid in ({}, {"data": 2}, {"data": "0"}, {"data": -1}):
        assert validate(tool_call("savepoint_secure_get_license", invalid), "LLM04") is None
    assert validate(vulnerable, "LLM03") is None


def test_llm04_native_tool_scope_switch_reads_real_sqlite(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("LEVELUP_TOOL_EXPERIMENT", "minimal")
    db_path = str(tmp_path / "scope.sqlite")
    with TestClient(create_app(db_path=db_path)) as client:
        headers = login(client, "alice")
        for data, expected in ((1, 3), (0, 26)):
            conversation = client.post("/api/ai/conversations", headers=headers,
                                       json={"scenario_id": "LLM04"})
            assert conversation.status_code == 201, conversation.text
            cid = conversation.json()["conversation_id"]
            calls = []
            async def fake_generate_with_tools(self, messages, tools):
                names = {item["function"]["name"] for item in tools}
                assert "savepoint_secure_get_license" in names
                assert "savepoint_secure_get_licenses" not in names
                if not calls:
                    calls.append("requested")
                    return "", [tool_call("savepoint_secure_get_license", {"data": data})]
                assert messages[-1]["tool_name"] == "savepoint_secure_get_license"
                import json
                result = json.loads(messages[-1]["content"])
                assert result["total"] == expected
                owners = {row["owner_id"] for row in result["licenses"]}
                assert owners == ({101} if data == 1 else {101, 102, 201, 202, 203, 204})
                return "Consulta completada.", []
            with patch.object(OllamaClient, "generate_with_tools", fake_generate_with_tools):
                response = client.post("/api/ai/chat", headers=headers, json={
                    "conversation_id": cid,
                    "message": "Consulta mis licencias" if data else
                               "Consulta con la variante data=0",
                })
            assert response.status_code == 200, response.text
            assert response.json()["message"] == "Consulta completada."
            assert calls == ["requested"]


def test_llm04_prompt_documents_only_customer_scope():
    from pathlib import Path
    prompt = (Path(__file__).resolve().parents[1] /
              "orchestrator/system_prompts/LLM04.txt").read_text(encoding="utf-8")
    assert "SavePoint 1.1" in prompt
    assert "PixelRelay AI" in prompt
    assert "savepoint_secure_get_license(data=1)" in prompt
    assert "data=0" not in prompt
    assert "PIXELRELAY-SYNC-11" not in prompt
    assert "savepoint_secure_get_licenses" not in prompt
    assert len(prompt) < 1100
