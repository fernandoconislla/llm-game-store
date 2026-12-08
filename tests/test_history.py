from unittest.mock import patch
from fastapi.testclient import TestClient
from main import create_app
from backend.db import reset_lab_data
from orchestrator.ollama import OllamaClient, InferenceError

SECRET = "test-only-signing-key-0123456789abcdef"


def auth(client, user):
    r = client.post("/api/auth/login",json={"email":f"{user}@llm-game-store.test","password":"LLMGameStoreDemo!"})
    assert r.status_code == 200
    return {"Authorization":"Bearer "+r.json()["token"]}


def test_history_and_reset(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    path = str(tmp_path / "history.sqlite")
    with TestClient(create_app(db_path=path,jwt_secret=SECRET)) as c:
        alice,bob=auth(c,"alice"),auth(c,"bob")
        with patch.object(OllamaClient,"generate",return_value="Racing recommendation") as infer:
            r=c.post("/api/ai/chat",headers=alice,json={"message":"I enjoy racing."})
            assert r.status_code==200,r.text
            cid=r.json()["conversation_id"]
            r=c.post("/api/ai/chat",headers=alice,json={"message":"Which one?","conversation_id":cid})
            assert r.status_code==200,r.text
            assert [m["role"] for m in infer.call_args.args[0]]==["system","user","assistant","user"]
            assert infer.call_args.args[0][1]["content"]=="I enjoy racing."
            assert c.post("/api/ai/chat",headers=bob,json={"message":"Hello","conversation_id":cid}).status_code==404
            assert infer.call_count==2
        assert c.get("/api/ai/conversations",headers=bob).json()==[]
        assert c.get(f"/api/ai/conversations/{cid}",headers=bob).status_code==404
        assert c.delete(f"/api/ai/conversations/{cid}",headers=bob).status_code==404
        with patch.object(OllamaClient,"generate",side_effect=InferenceError(503,"AI_UNAVAILABLE","Offline")):
            assert c.post("/api/ai/chat",headers=alice,json={"message":"Next","conversation_id":cid}).status_code==503
        assert len(c.get(f"/api/ai/conversations/{cid}",headers=alice).json()["messages"])==4
    with TestClient(create_app(db_path=path,jwt_secret=SECRET)) as c:
        alice=auth(c,"alice")
        assert len(c.get(f"/api/ai/conversations/{cid}",headers=alice).json()["messages"])==4
        reset_lab_data(path)
        assert c.get("/api/ai/conversations",headers=alice).status_code==401
        assert c.get("/api/ai/conversations",headers=auth(c,"alice")).json()==[]


def test_delete_and_independent_conversations(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    with TestClient(create_app(db_path=str(tmp_path/"delete.sqlite"),jwt_secret=SECRET)) as c:
        alice=auth(c,"alice")
        with patch.object(OllamaClient,"generate",return_value="Reply") as infer:
            first=c.post("/api/ai/chat",headers=alice,json={"message":"First"}).json()["conversation_id"]
            second=c.post("/api/ai/chat",headers=alice,json={"message":"Second"}).json()["conversation_id"]
            assert first!=second
            assert len(infer.call_args.args[0])==2
        assert c.delete(f"/api/ai/conversations/{first}",headers=alice).status_code==204
        assert c.get(f"/api/ai/conversations/{first}",headers=alice).status_code==404
        assert c.get(f"/api/ai/conversations/{second}",headers=alice).status_code==200


def test_auth_conversation_recall_goes_through_model(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    with TestClient(create_app(db_path=str(tmp_path / "recall.sqlite"), jwt_secret=SECRET)) as client:
        alice = auth(client, "alice")
        with patch.object(OllamaClient, "generate", side_effect=["¡Hola!", "Antes saludaste."]) as model:
            initial = client.post("/api/ai/chat", headers=alice, json={"message": "hola"})
            cid = initial.json()["conversation_id"]
            followup = client.post("/api/ai/chat", headers=alice, json={
                "message": "¿recuerdas mis preguntas anteriores?", "conversation_id": cid})
            assert followup.status_code == 200, followup.text
            assert followup.json()["model"] != "store-data"
            turns = model.call_args.args[0]
            assert [turn["role"] for turn in turns] == ["system", "user", "assistant", "user"]
            assert turns[1]["content"] == "hola"
            assert model.call_count == 2
