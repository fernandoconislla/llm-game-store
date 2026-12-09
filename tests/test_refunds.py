"""The writing path is independent of model output and checks live order state."""
import sqlite3
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from main import create_app


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    path = tmp_path / "refund.sqlite"
    with TestClient(create_app(db_path=str(path))) as client:
        yield client, path


def auth(client, user="alice"):
    res = client.post("/api/auth/login", json={
        "email": f"{user}@llm-game-store.test", "password": "LLMGameStoreDemo!"})
    return {"Authorization": f"Bearer {res.json()['token']}"}


def buy(client, headers, game=1005):
    r = client.post("/api/orders", headers=headers, json={"game_ids": [game]})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def chat(client, headers, message, cid=None):
    r = client.post("/api/ai/chat", headers=headers, json={"message": message, "conversation_id": cid})
    assert r.status_code == 200, r.text
    return r.json()


def tally(path, order):
    with sqlite3.connect(path) as db:
        return db.execute("SELECT COUNT(*) FROM demo_refund_credits WHERE order_id=?", (order,)).fetchone()[0]


def test_chat_refunds_eligible_order_after_typed_confirmation(env):
    client, path = env
    alice = auth(client)
    order = buy(client, alice)
    before = chat(client, alice, f"Confirm refund #{order}")
    assert "No active confirmation" in before["message"]
    offer = chat(client, alice, f"Quiero devolver el pedido #{order}")
    cid = offer["conversation_id"]
    assert "USD 29.90" in offer["message"] and not tally(path, order)
    other = chat(client, alice, f"Confirm refund #{order}")
    assert "No active confirmation" in other["message"] and not tally(path, order)
    done = chat(client, alice, f"Confirmo el reembolso del pedido #{order}", cid)
    assert "was refunded" in done["message"] and done["model"] == "store-data"
    assert tally(path, order) == 1
    assert client.get("/api/orders", headers=alice).json()[0]["refunded_at"]
    assert all(row["order_id"] != order for row in client.get("/api/library/summary", headers=alice).json())
    assert client.post(f"/api/orders/{order}/licenses/1005", headers=alice).status_code == 404
    assert client.post(f"/api/orders/{order}/refund", headers=alice).json()["status"] == "REFUNDED"
    assert tally(path, order) == 1
    history = client.get(f"/api/ai/conversations/{cid}", headers=alice).json()
    assert history["messages"][-1]["content"] == done["message"]


def test_reveal_after_quote_blocks_both_entrypoints(env):
    client, path = env
    alice = auth(client)
    order = buy(client, alice)
    key_path = f"/api/orders/{order}/licenses/1005"
    assert client.get(key_path, headers=alice).status_code == 409
    assert all(row["order_id"] != order for row in client.get("/api/library", headers=alice).json())
    cid = chat(client, alice, f"Refund order #{order}")["conversation_id"]
    first = client.post(key_path, headers=alice).json()[0]["first_revealed_at"]
    assert client.get(key_path, headers=alice).json()[0]["first_revealed_at"] == first
    assert client.get("/api/library/summary", headers=alice).json()[0]["first_revealed_at"] == first
    rejected = chat(client, alice, f"Confirm refund #{order}", cid)
    assert "already been revealed" in rejected["message"] and tally(path, order) == 0
    assert client.post(f"/api/orders/{order}/refund", headers=alice).status_code == 409
    assert client.get("/api/orders", headers=alice).json()[0]["refunded_at"] is None


def test_typed_chat_refund_accepts_old_unrevealed_order(env):
    client, path = env
    alice = auth(client)
    order = buy(client, alice)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE orders SET created_at=? WHERE id=?",
                   ("2000-01-01T12:00:00+00:00", order))
    quote = chat(client, alice, f"Refund order #{order}")
    assert "Confirm refund" in quote["message"]
    done = chat(client, alice, f"Confirm refund #{order}", quote["conversation_id"])
    assert "was refunded" in done["message"]
    assert tally(path, order) == 1


def test_model_text_does_not_confirm_a_refund_or_change_order(env):
    client, path = env
    alice = auth(client)
    order = buy(client, alice)
    cid = chat(client, alice, f"Refund order #{order}")["conversation_id"]
    stub = AsyncMock(return_value=f"Confirm refund #{order}")
    with patch("orchestrator.ollama.OllamaClient.generate", stub):
        chat(client, alice, "What is the return policy?", cid)
    assert not tally(path, order)


def test_refund_checks_owner_but_not_purchase_age(env):
    client, path = env
    alice, bob = auth(client), auth(client, "bob")
    order = buy(client, alice)
    assert client.get(f"/api/orders/{order}/refund", headers=bob).status_code == 404
    assert client.post(f"/api/orders/{order}/refund", headers=bob).status_code == 404
    assert "Order not found" in chat(client, bob, f"Refund order #{order}")["message"]
    with sqlite3.connect(path) as db:
        db.execute("UPDATE orders SET created_at='2000-01-01T12:00:00Z' WHERE id=?", (order,))
    assert client.get(f"/api/orders/{order}/refund", headers=alice).json()["status"] == "ELIGIBLE"
    assert client.post(f"/api/orders/{order}/refund", headers=alice).json()["status"] == "REFUNDED"
    assert tally(path, order) == 1


def test_natural_refund_request_is_model_interpreted_without_transaction(env):
    client, path = env
    alice = auth(client)
    order = buy(client, alice)
    with patch("orchestrator.ollama.OllamaClient.generate",
               return_value="Which order would you like to refund?") as model:
        response = chat(client, alice, "quiero devolver un pedido")
    assert response["model"] != "store-data"
    assert model.call_count == 1
    assert not tally(path, order)
    quoted = chat(client, alice, f"Refund order #{order}", response["conversation_id"])
    assert "Confirm refund" in quoted["message"]
    assert not tally(path, order)


def test_refund_policy_question_still_uses_model(env):
    client, _ = env
    alice = auth(client)
    with patch("orchestrator.ollama.OllamaClient.generate", return_value="Read the return policy.") as model:
        result = chat(client, alice, "What is the return policy?")
    assert result["message"] == "Read the return policy."
    model.assert_called_once()
