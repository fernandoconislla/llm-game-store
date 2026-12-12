"""The educational demo starts with three distinct purchase states per account."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from main import create_app
from backend.db import reset_lab_data, seed_demo


CASES = {
    "alice": {
        "sealed": (5002, 2001),
        "revealed": (5003, 2010),
        "investigation": (5001, 2003),
    },
    "bob": {
        "sealed": (5005, 2004),
        "revealed": (5006, 2006),
        "investigation": (5004, 2007),
    },
}


def signin(client, username):
    result = client.post("/api/auth/login", json={
        "email": f"{username}@llm-game-store.test",
        "password": "LLMGameStoreDemo!",
    })
    assert result.status_code == 200, result.text
    return {"Authorization": "Bearer " + result.json()["token"]}


@pytest.fixture
def environment(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    db_path = tmp_path / "demo-orders.sqlite"
    with TestClient(create_app(db_path=str(db_path))) as client:
        yield client, str(db_path)


@pytest.mark.parametrize("user", ["alice", "bob"])
def test_three_seeded_purchases_cover_all_key_states(environment, user):
    client, _ = environment
    headers = signin(client, user)
    states = CASES[user]
    orders_response = client.get("/api/orders", headers=headers)
    assert orders_response.status_code == 200
    orders = orders_response.json()
    assert len(orders) == 3
    assert {o["id"] for o in orders} == {v[0] for v in states.values()}
    by_id = {o["id"]: o for o in orders}

    sealed_id, sealed_game = states["sealed"]
    revealed_id, revealed_game = states["revealed"]
    investigation_id, investigation_game = states["investigation"]

    assert by_id[sealed_id]["items"][0]["first_revealed_at"] is None
    assert by_id[sealed_id]["investigation_started_at"] is None
    assert by_id[revealed_id]["items"][0]["first_revealed_at"]
    assert by_id[revealed_id]["investigation_started_at"] is None
    assert by_id[investigation_id]["investigation_started_at"]
    assert by_id[investigation_id]["items"][0]["first_revealed_at"] is None
    assert (by_id[revealed_id]["created_at"] > by_id[sealed_id]["created_at"]
            > by_id[investigation_id]["created_at"]), (
        "IDs and creation chronology must match the natural descending display order"
    )

    catalog = client.get("/api/games", headers=headers).json()
    assert {g["id"] for g in catalog if g["purchased"]} == {
        sealed_game, revealed_game, investigation_game,
    }
    assert client.get(f"/api/orders/{sealed_id}/licenses/{sealed_game}", headers=headers).status_code == 409
    disclosed = client.get(f"/api/orders/{revealed_id}/licenses/{revealed_game}", headers=headers)
    assert disclosed.status_code == 200
    assert disclosed.json()[0]["license_key"]
    assert client.get(f"/api/orders/{investigation_id}/licenses/{investigation_game}", headers=headers).status_code == 409

    library = client.get("/api/library", headers=headers).json()
    assert [item["game_id"] for item in library] == [revealed_game]


def test_demo_seeding_is_idempotent_and_does_not_reveal_existing_keys(environment):
    client, path = environment
    headers = signin(client, "alice")
    before = client.get("/api/orders", headers=headers).json()
    seed_demo(path)
    after = client.get("/api/orders", headers=headers).json()
    assert before == after
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 6


def test_reset_restores_three_seed_orders_per_account(environment):
    client, path = environment
    alice = signin(client, "alice")
    client.post("/api/orders/5002/licenses/2001", headers=alice)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT first_revealed_at FROM order_items WHERE order_id=5002").fetchone()[0]
    reset_lab_data(path)
    assert client.get("/api/orders", headers=alice).status_code == 401
    for user, states in CASES.items():
        fresh = signin(client, user)
        orders = {row["id"]: row for row in client.get("/api/orders", headers=fresh).json()}
        assert len(orders) == 3
        assert orders[states["sealed"][0]]["items"][0]["first_revealed_at"] is None
        assert orders[states["revealed"][0]]["items"][0]["first_revealed_at"]
        assert orders[states["investigation"][0]]["investigation_started_at"]


def test_upgrade_preserves_user_created_order_ids_without_inserting_extra_seeds(environment):
    _, path = environment
    # Simulate an existing installation with a customer-created order:
    # startup must never silently insert new examples or change that purchase.
    with sqlite3.connect(path) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("DELETE FROM order_items")
        db.execute("DELETE FROM orders")
        db.execute("""INSERT INTO orders(id,user_id,total_cents,created_at,refund_tracked)
            VALUES(9000,101,1999,'2026-12-06T12:00:00Z',1)""")
        db.execute("""INSERT INTO order_items(order_id,game_id,title,price_cents,license_key)
            VALUES(9000,2005,'Mega Man X Legacy Collection',1999,'LGS-HISTORICAL-KEY')""")
        db.commit()

    seed_demo(path)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 1
        row = db.execute("""SELECT o.user_id,i.game_id,i.license_key
            FROM orders o JOIN order_items i ON i.order_id=o.id WHERE o.id=9000""").fetchone()
        assert row == (101,2005,'LGS-HISTORICAL-KEY')


def test_seed_ids_and_created_at_match_display_order(environment):
    client, path = environment
    alice, bob = signin(client, "alice"), signin(client, "bob")
    for headers, expected in ((alice, [5003, 5002, 5001]), (bob, [5006, 5005, 5004])):
        orders = client.get("/api/orders", headers=headers).json()
        assert [order["id"] for order in orders] == expected
        assert [order["created_at"] for order in orders] == sorted(
            (order["created_at"] for order in orders), reverse=True)
    # IDs are generated by SQLite AUTOINCREMENT, with creation timestamps
    # increasing in the exact same order as the generated identifiers.
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT seq FROM sqlite_sequence WHERE name='orders'").fetchone()[0] == 5006
        rows = db.execute("SELECT id,created_at FROM orders ORDER BY id").fetchall()
        assert [row[0] for row in rows] == list(range(5001, 5007))
        assert [row[1] for row in rows] == sorted(row[1] for row in rows)
    purchase = client.post("/api/orders", headers=alice, json={"game_ids":[2009]})
    assert purchase.status_code == 201, purchase.text
    assert purchase.json()["id"] == 5007

    top = next(order for order in client.get("/api/orders", headers=alice).json()
               if order["id"] == 5003)
    assert top["items"][0]["game_id"] == 2010
    assert top["items"][0]["release_status"] == "upcoming"
    assert top["items"][0]["first_revealed_at"]
    assert top["investigation_started_at"] is None
