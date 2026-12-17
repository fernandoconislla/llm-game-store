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
    result = ask(client, headers, "/search Portal")
    cid = result["conversation_id"]
    card, = client.get("/api/games", params={"q": "Portal"}).json()
    id = card["id"]
    assert card["title"] in result["message"] and f"ID {id}" in result["message"]
    details = ask(client, headers, f"/game {id}", conversation_id=cid)
    record = client.get(f"/api/games/{id}").json()
    assert record["title"] in details["message"]
    offer = next(o for o in record["offers"] if o["platform"] == "PC")
    stock = ask(client, headers, f"/stock {id} pc", conversation_id=cid)
    assert f"PC · USD {offer['price']:.2f} · {offer['available']} in stock" in stock["message"]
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


def test_orders_lists_all_purchases_and_order_shortcuts_still_select_one(client):
    alice = login(client, "alice")
    owned = {item["game_id"] for order in client.get("/api/orders", headers=alice).json()
             for item in order["items"]}
    available = [game for game in client.get("/api/games").json()
                 if game["id"] not in owned]
    for game in available[:7]:
        purchase = client.post("/api/orders", headers=alice,
                               json={"game_ids": [game["id"]]})
        assert purchase.status_code == 201, purchase.text

    api = client.get("/api/orders", headers=alice).json()
    assert len(api) == 10
    all_orders = ask(client, alice, "/orders")["message"]
    for order in api:
        assert f"Order #{order['id']}" in all_orders
    assert "Key revealed: No" in all_orders

    latest = ask(client, alice, "/order")["message"]
    assert f"Order #{api[0]['id']}" in latest
    assert "Order #5001" not in latest
    by_id = ask(client, alice, "/order 5001")["message"]
    assert "Order #5001" in by_id
    assert "Key revealed: No" in by_id
    natural = ask(client, alice, "Resume mi último pedido")["message"]
    assert f"Order #{api[0]['id']}" in natural

    bob = login(client, "bob")
    denied = ask(client, bob, f"/order {api[0]['id']}")["message"]
    assert "Order not found" in denied
