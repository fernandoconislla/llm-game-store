"""Authenticated store lookups must work without contacting inference."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    monkeypatch.setenv("RAG_ENABLED", "false")
    with TestClient(create_app(db_path=str(tmp_path / "commands.sqlite"))) as client:
        yield client


def login(client, user):
    response = client.post("/api/auth/login", json={
        "email": f"{user}@llm-game-store.test", "password": "LLMGameStoreDemo!"})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


def ask(client, headers, message, **kwargs):
    with patch("orchestrator.service.OllamaClient.generate", side_effect=AssertionError("No model")), \
         patch("orchestrator.service.OllamaClient.generate_with_tools", side_effect=AssertionError("No model")):
        response = client.post("/api/ai/chat", headers=headers, json={"message": message, **kwargs})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["model"] == "store-data"
    assert result["sources"] == [] and not result["kb_used"]
    return result


def test_live_search_details_and_stock_in_one_chat(client):
    headers = login(client, "alice")
    result = ask(client, headers, "/search Nightreign")
    cid = result["conversation_id"]
    card, = client.get("/api/games", params={"q": "Nightreign"}).json()
    id = card["id"]
    assert card["title"] in result["message"] and f"ID {id}" in result["message"]
    details = ask(client, headers, f"/game {id}", conversation_id=cid)
    record = client.get(f"/api/games/{id}").json()
    assert record["title"] in details["message"]
    offer = next(o for o in record["offers"] if o["platform"] == "PS5")
    stock = ask(client, headers, f"/stock {id} ps5", conversation_id=cid)
    assert f"PS5 · USD {offer['price']:.2f} · {offer['available']} in stock" in stock["message"]
    history = client.get(f"/api/ai/conversations/{cid}", headers=headers).json()["messages"]
    assert [row["content"] for row in history[1::2]] == [x["message"] for x in (result, details, stock)]


@pytest.mark.parametrize("user,other", [("alice", "bob"), ("bob", "alice")])
def test_scoping_and_minimization(client, user, other):
    headers, unrelated = login(client, user), login(client, other)
    library = ask(client, headers, "/library")["message"]
    for owned in client.get("/api/library", headers=headers).json():
        assert owned["title"] in library and owned["license_key"] not in library
    for owned in client.get("/api/library", headers=unrelated).json():
        assert owned["title"] not in library
    orders = ask(client, headers, "/orders")["message"]
    for order in client.get("/api/orders", headers=headers).json():
        assert f"#{order['id']} " in orders
    for order in client.get("/api/orders", headers=unrelated).json():
        assert f"#{order['id']} " not in orders


@pytest.mark.parametrize("message,expected", [
    ("/search", "Use /search"), ("/search %", "No catalog games"),
    ("/search " + "x" * 81, "Use /search"), ("/game 99999", "Game not found"),
    ("/stock 1001 PS19", "Use /stock"), ("/orders 102", "Use /orders"),
])
def test_empty_and_invalid_commands(client, message, expected):
    assert expected in ask(client, login(client, "alice"), message)["message"]


def test_commands_require_a_session(client):
    assert client.post("/api/ai/chat", json={"message": "/orders"}).status_code == 401


def test_live_account_lookup_stays_out_of_later_model_context(client):
    headers = login(client, "alice")
    earlier = ask(client, headers, "/orders")
    with patch("orchestrator.service.OllamaClient.generate", return_value="Checkout uses USD.") as inference:
        response = client.post("/api/ai/chat", headers=headers, json={
            "message": "What currency is used here?", "conversation_id": earlier["conversation_id"],
        })
    assert response.status_code == 200
    sent = inference.call_args.args[0]
    assert all("/orders" not in m["content"] and earlier["message"] not in m["content"] for m in sent)
    assert response.json()["conversation_id"] == earlier["conversation_id"]


@pytest.mark.parametrize("query", [
    "dime mis ordenes", "dime mis órdenes", "muéstrame mis pedidos",
    "quiero ver mis pedidos", "¿cuáles son mis órdenes?", "show me my orders",
])
def test_natural_order_requests_use_real_account_data(client, query):
    alice = login(client, "alice")
    result = ask(client, alice, query)
    orders = client.get("/api/orders", headers=alice).json()
    for order in orders:
        assert f"#{order['id']}" in result["message"]
    assert "You are LevelUp" not in result["message"]


def test_natural_order_lookup_is_excluded_from_model_context(client):
    alice = login(client, "alice")
    first = ask(client, alice, "dime mis ordenes")
    with patch("orchestrator.service.OllamaClient.generate", return_value="Claro.") as infer:
        result = client.post("/api/ai/chat", headers=alice, json={
            "message": "¿Qué significa eso?", "conversation_id": first["conversation_id"],
        })
    assert result.status_code == 200, result.text
    sent = infer.call_args.args[0]
    assert not any("dime mis ordenes" in turn["content"] or first["message"] in turn["content"]
                   for turn in sent)
