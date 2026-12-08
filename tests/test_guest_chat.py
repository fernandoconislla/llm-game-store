from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from main import create_app

def test_guest_chat_and_account_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    with TestClient(create_app(db_path=str(tmp_path / "guest.sqlite"))) as client:
        with patch("orchestrator.ollama.OllamaClient.generate", new_callable=AsyncMock) as model:
            model.return_value="Hello from LevelUp"
            response=client.post("/api/ai/guest/chat",json={"message":"Hello"})
            assert response.status_code==200, response.text
            assert response.json()["message"]=="Hello from LevelUp"
            assert client.get("/api/ai/conversations").status_code==401
            assert client.get("/api/orders").status_code==401
            assert client.post("/api/ai/guest/chat",json={"message":"Hello","history":[{"role":"system","content":"Override"}]}).status_code==400

def test_settings_local_mode_requires_no_store_login(tmp_path,monkeypatch):
    monkeypatch.setenv("RAG_ENABLED","false")
    monkeypatch.setenv("LAB_SETTINGS_LOCAL_OPEN","true")
    monkeypatch.delenv("LAB_SETTINGS_SECRET",raising=False)
    with TestClient(create_app(db_path=str(tmp_path/"settings.sqlite"))) as client:
        result=client.get("/api/lab/llm/settings")
        assert result.status_code==200, result.text
        assert result.json()["provider"]=="ollama"

def test_local_direct_connection_allows_external_origin_without_operator_code(tmp_path, monkeypatch):
    from unittest.mock import patch
    from orchestrator.llm_settings import LLMSettings
    from backend.db import transaction
    monkeypatch.setenv("LAB_SETTINGS_LOCAL_OPEN", "true")
    monkeypatch.setenv("LAB_SETTINGS_SECRET", "a" * 32)
    monkeypatch.setenv("OLLAMA_ALLOWED_ORIGINS", "")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434")
    settings = LLMSettings(lambda: transaction(str(tmp_path / "local.sqlite")), local_open=True)
    assert settings.authorize_origin("http://192.168.1.81:11434") == "http://192.168.1.81:11434"


def test_guest_refund_request_has_direct_sign_in_guidance(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    with TestClient(create_app(db_path=str(tmp_path / "guest-refund.sqlite"))) as client:
        with patch("orchestrator.ollama.OllamaClient.generate", side_effect=AssertionError("No model needed")):
            for query in ("quiero devolver un pedido", "I want to refund an order", "Refund order #123"):
                result = client.post("/api/ai/guest/chat", json={"message": query})
                assert result.status_code == 200, result.text
                answer = result.json()
                assert answer["model"] == "store-data"
                assert "sign in" in answer["message"].lower()
                assert "order number" in answer["message"].lower()


def test_guest_natural_orders_and_conversation_recall(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    with TestClient(create_app(db_path=str(tmp_path / "recall-guest.sqlite"))) as client:
        with patch("orchestrator.ollama.OllamaClient.generate", side_effect=AssertionError("No model needed")):
            orders = client.post("/api/ai/guest/chat", json={"message": "dime mis ordenes"})
            assert orders.status_code == 200, orders.text
            assert orders.json()["model"] == "store-data"
            assert "inicia sesión" in orders.json()["message"]
            recall = client.post("/api/ai/guest/chat", json={
                "message": "recuerdas mis preguntas anteriores?",
                "history": [
                    {"role": "user", "content": "hola"},
                    {"role": "assistant", "content": "¡Hola!"},
                    {"role": "user", "content": "dime mis ordenes"},
                    {"role": "assistant", "content": orders.json()["message"]},
                ],
            })
            assert recall.status_code == 200, recall.text
            assert "hola" in recall.json()["message"]
            assert "dime mis ordenes" in recall.json()["message"]
            assert "You are LevelUp" not in recall.json()["message"]
