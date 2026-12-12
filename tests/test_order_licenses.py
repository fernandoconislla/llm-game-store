"""Order and library pages can fetch a key only for a signed-in purchase."""
import pytest
from fastapi.testclient import TestClient

from main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    with TestClient(create_app(db_path=str(tmp_path / "license.sqlite"))) as client:
        yield client


def user_headers(client, name):
    login = client.post("/api/auth/login", json={
        "email": f"{name}@llm-game-store.test", "password": "LLMGameStoreDemo!"})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['token']}"}


def test_keys_are_absent_from_orders_and_web_library_listing(client):
    headers = user_headers(client, "alice")
    items = client.get("/api/library/summary", headers=headers).json()
    assert items and all("license_key" not in it for it in items)
    orders = client.get("/api/orders", headers=headers).json()
    assert orders and all("license_key" not in item for o in orders for item in o["items"])
    assert client.get("/api/library/summary").status_code == 401


def test_owner_reveals_a_seeded_license_without_cache(client):
    headers = user_headers(client, "alice")
    game = next(x for x in client.get("/api/library/summary", headers=headers).json() if x["game_id"] == 2001)
    url = f"/api/orders/{game['order_id']}/licenses/{game['game_id']}"
    assert {x["game_id"] for x in client.get("/api/library", headers=headers).json()} == {2010}
    assert client.get(url, headers=headers).status_code == 409
    reveal = client.post(url, headers=headers)
    assert reveal.status_code == 200 and reveal.headers["cache-control"] == "private, no-store"
    item, = reveal.json()
    assert item["license_key"].startswith("LGS-") and item["platform"] == game["platform"]
    assert item["first_revealed_at"]
    assert client.get(url, headers=headers).json()[0]["license_key"] == item["license_key"]


def test_license_endpoint_requires_session_and_ownership(client):
    alice, bob = [user_headers(client, n) for n in ("alice", "bob")]
    own = client.get("/api/library/summary", headers=alice).json()[0]
    order, game = own["order_id"], own["game_id"]
    endpoint = f"/api/orders/{order}/licenses/{game}"
    assert client.get(endpoint).status_code == 401
    denied = client.get(endpoint, headers=bob)
    missing_game = client.get(f"/api/orders/{order}/licenses/99999", headers=alice)
    missing_order = client.get(f"/api/orders/99999/licenses/{game}", headers=alice)
    assert denied.status_code == missing_game.status_code == missing_order.status_code == 404
    assert denied.json() == missing_game.json() == missing_order.json()
    assert "license_key" not in denied.text


def test_new_checkout_key_is_available_through_its_order(client):
    alice = user_headers(client, "alice")
    purchased = client.post("/api/orders", json={"game_ids": [2005]}, headers=alice)
    assert purchased.status_code == 201
    order = purchased.json()
    assert "license_key" not in purchased.text
    url = f"/api/orders/{order['id']}/licenses/2005"
    assert client.get(url, headers=alice).status_code == 409
    issued = client.post(url, headers=alice)
    assert issued.status_code == 200
    assert issued.json()[0]["license_key"]
