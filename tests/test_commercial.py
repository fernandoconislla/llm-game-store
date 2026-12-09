import pytest
import jwt
from fastapi.testclient import TestClient
from backend.main import create_app

SECRET = "test-only-signing-key-0123456789abcdef"
RESET = "test-only-reset-secret-0123456789abcdef"

@pytest.fixture
def client(tmp_path):
    path = tmp_path / "store.sqlite"
    with TestClient(create_app(db_path=str(path),
                               jwt_secret=SECRET, reset_secret=RESET)) as c:
        c.test_db_path = path
        yield c

def login(c, user="alice"):
    response = c.post("/api/auth/login", json={
        "email": f"{user}@llm-game-store.test", "password": "LLMGameStoreDemo!"})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}

def test_catalog_and_docs(client):
    games = client.get("/api/games").json()
    assert len(games) == 10
    assert all(not g["purchased"] for g in games)
    assert client.get("/api/games/2001").json()["offers"]
    assert client.get("/api/games?q=Horizon").json()[0]["id"] == 2001
    assert client.get(games[0]["image"]).status_code == 200
    schema = client.get("/api/openapi.json").json()
    assert schema["info"]["title"] == "LLM Game Store API"
    paths = {p: methods for p, methods in schema["paths"].items() if not p.startswith("/api/ai/")}
    assert {path: set(operations) for path, operations in paths.items()} == {
        "/api/auth/login": {"post"},
        "/api/auth/web-login": {"post"},
        "/api/auth/logout": {"post"},
        "/api/me": {"get"},
        "/api/games": {"get"},
        "/api/games/{id}": {"get"},
        "/api/orders": {"get", "post"},
        "/api/orders/{order_id}/licenses/{game_id}": {"get", "post"},
        "/api/orders/{order_id}/refund": {"get", "post"},
        "/api/library": {"get"},
        "/api/library/summary": {"get"},
    }
    assert paths["/api/orders/{order_id}/licenses/{game_id}"]["get"]["security"] == [{"HTTPBearer": []}]
    assert "/api/auth/register" not in paths
    assert client.post("/api/auth/register", json={}).status_code == 404

def test_every_product_is_pc_only_with_detailed_storefront_metadata(client):
    from backend.demo_data import GAME_DETAILS
    catalog = client.get("/api/games").json()
    assert len(catalog) == 10
    for game in catalog:
        response = client.get(f"/api/games/{game['id']}")
        assert response.status_code == 200, response.text
        detail = response.json()
        assert detail["platform"] == "PC"
        assert len(detail["offers"]) == 1
        assert detail["offers"][0]["platform"] == "PC"
        assert len(detail["description"]) >= 120
        assert detail["genre"] == GAME_DETAILS[game["id"]]["genre"]
        assert len(detail["features"]) == 3
    alice = login(client)
    rejected = client.post("/api/orders", headers=alice, json={
        "items": [{"game_id": 2005, "platform": "PS5", "quantity": 1}]})
    assert rejected.status_code == 400
    assert client.post("/api/orders", headers=alice, json={
        "items": [{"game_id": 2005, "platform": "Xbox Series X|S", "quantity": 1}]
    }).status_code == 400
    purchase = client.post("/api/orders", headers=alice, json={"game_ids": [2005]})
    assert purchase.status_code == 201
    assert purchase.json()["items"][0]["platform"] == "PC"


def test_database_reinitialization_preserves_current_orders_and_licenses(tmp_path):
    from backend.db import initialize_database, transaction

    path = str(tmp_path / "reinitialization.sqlite")
    initialize_database(path)
    with transaction(path) as db:
        before_key = db.execute(
            "SELECT license_key FROM order_items WHERE order_id=5001"
        ).fetchone()[0]
        db.execute("UPDATE games SET description=? WHERE id=2002",
                   ("Customized demonstration description",))
        db.execute("UPDATE order_items SET first_revealed_at=? WHERE order_id=5001",
                   ("2026-12-09T00:00:00Z",))
    initialize_database(path)
    initialize_database(path)
    with transaction(path) as db:
        assert db.execute("SELECT COUNT(*) FROM games WHERE active=1").fetchone()[0] == 10
        assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 2
        row = db.execute(
            "SELECT license_key,first_revealed_at FROM order_items WHERE order_id=5001"
        ).fetchone()
        assert tuple(row) == (before_key, "2026-12-09T00:00:00Z")
        assert db.execute("SELECT description FROM games WHERE id=2002").fetchone()[0] == (
            "Customized demonstration description"
        )


def test_account_isolation(client):
    alice, bob = login(client), login(client, "bob")
    assert client.get("/api/me", headers=alice).json()["id"] == 101
    assert client.get("/api/me", headers=bob).json()["id"] == 102
    assert [x["id"] for x in client.get("/api/orders", headers=alice).json()] == [5001]
    assert [x["id"] for x in client.get("/api/orders", headers=bob).json()] == [5003]
    assert [x["game_id"] for x in client.get("/api/library/summary", headers=alice).json()] == [2001]
    assert [x["game_id"] for x in client.get("/api/library/summary", headers=bob).json()] == [2004]
    assert client.get("/api/library", headers=alice).json() == []
    assert client.get("/api/library", headers=bob).json() == []
    assert client.post("/api/orders/5001/licenses/2001", headers=alice).status_code == 200
    assert client.post("/api/orders/5003/licenses/2004", headers=bob).status_code == 200
    a = client.get("/api/library", headers=alice).json()
    b = client.get("/api/library", headers=bob).json()
    assert a[0]["license_key"] != b[0]["license_key"]
    assert a[0]["license_key"].startswith("LGS-")
    assert b[0]["license_key"].startswith("LGS-")

@pytest.mark.parametrize("path", ["/api/me", "/api/orders", "/api/library"])
def test_auth_required(client, path):
    assert client.get(path).status_code == 401

def test_invalid_credentials_and_legacy_key(client):
    assert client.post("/api/auth/login", json={"email":"alice@llm-game-store.test","password":"wrong"}).status_code == 401
    from datetime import datetime, timedelta, timezone
    bad = jwt.encode({"sub":"102","exp":datetime.now(timezone.utc)+timedelta(hours=1)},
                     "SIMA_STORE_SECRET", algorithm="HS256")
    assert client.get("/api/me", headers={"Authorization":"Bearer "+bad}).status_code == 401
    assert client.get("/api/games", headers={"Authorization":"Bearer bad"}).status_code == 401

def test_invalid_browser_cookie_does_not_block_public_storefront(client):
    # Simulate a revoked/unknown browser session that the browser still sends.
    client.cookies.set("lgs_session", "f" * 64)
    assert client.get("/api/me").status_code == 401
    catalog = client.get("/api/games")
    assert catalog.status_code == 200
    assert len(catalog.json()) == 10
    assert all(game["purchased"] is False for game in catalog.json())
    detail = client.get("/api/games/2001")
    assert detail.status_code == 200
    assert detail.json()["purchased"] is False
    # Protected data remains inaccessible.
    assert client.get("/api/orders").status_code == 401
    assert client.get("/api/library").status_code == 401
    # Deliberately supplied invalid JWTs remain rejected (not downgraded to guests).
    bad = {"Authorization": "Bearer nonexistent"}
    assert client.get("/api/games", headers=bad).status_code == 401
    assert client.get("/api/games/2001", headers=bad).status_code == 401


def test_checkout_and_stock(client):
    alice, bob = login(client), login(client, "bob")
    stock = client.get("/api/games/2005").json()["offers"][0]["available"]
    purchase = client.post("/api/orders", headers=alice, json={"game_ids":[2005]})
    assert purchase.status_code == 201, purchase.text
    assert purchase.json()["total"] == 19.99
    assert client.get("/api/games/2005", headers=alice).json()["purchased"]
    assert not client.get("/api/games/2005", headers=bob).json()["purchased"]
    assert client.get("/api/games/2005").json()["offers"][0]["available"] == stock - 1
    assert client.post("/api/orders", headers=alice, json={"game_ids":[2005]}).status_code == 409
    assert any(x["game_id"] == 2005 for x in client.get("/api/library/summary", headers=alice).json())
    assert not any(x["game_id"] == 2005 for x in client.get("/api/library", headers=bob).json())

@pytest.mark.parametrize("payload", [{"game_ids":[True]}, {"game_ids":[2005,2005]}, {"game_ids":[2005],"total":0}, {"game_ids":[]}])
def test_invalid_checkout(client, payload):
    assert client.post("/api/orders", headers=login(client), json=payload).status_code == 400

@pytest.mark.parametrize("payload", [
    {"game_ids": [2005, 2006]},
    {"game_ids": [2005, 2005]},
    {"items": [
        {"game_id": 2005, "platform": "PC", "quantity": 1},
        {"game_id": 2006, "platform": "PC", "quantity": 1},
    ]},
    {"items": [{"game_id": 2005, "platform": "PC", "quantity": 2}]},
])
def test_checkout_rejects_multiple_licenses_atomically(client, payload):
    alice = login(client)
    before = client.get("/api/orders", headers=alice).json()
    response = client.post("/api/orders", headers=alice, json=payload)
    assert response.status_code == 400, response.text
    after = client.get("/api/orders", headers=alice).json()
    assert after == before
    assert not client.get("/api/games/2005", headers=alice).json()["purchased"]


def test_one_game_one_key_checkout_and_sqlite_guard(client):
    import sqlite3
    from backend.db import transaction
    alice = login(client)
    result = client.post("/api/orders", headers=alice, json={
        "items": [{"game_id": 2005, "platform": "PC", "quantity": 1}]
    })
    assert result.status_code == 201, result.text
    order = result.json()
    assert len(order["items"]) == 1
    assert order["items"][0]["game_id"] == 2005
    with transaction(str(client.test_db_path)) as db:
        items = db.execute("SELECT id FROM order_items WHERE order_id=?", (order["id"],)).fetchall()
        assert len(items) == 1
        with pytest.raises(sqlite3.IntegrityError, match="ORDER_ALREADY_HAS_LICENSE"):
            db.execute("""INSERT INTO order_items(
                order_id,game_id,platform,title,price_cents,license_key
            ) VALUES(?,?,?,?,?,?)""", (order["id"], 2006, "PC", "Another game", 0, "TEST-EXTRA-KEY"))


def test_reset(client):
    alice = login(client)
    assert client.post("/api/orders", headers=alice, json={"game_ids":[2005]}).status_code == 201
    assert client.post("/api/lab/reset").status_code == 403
    assert client.post("/api/lab/reset",headers={"X-Lab-Reset-Code":RESET}).status_code == 200
    assert client.get("/api/me",headers=alice).status_code == 401
    assert len(client.get("/api/orders",headers=login(client)).json()) == 1

def test_reset_disabled_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("LAB_RESET_SECRET", raising=False)
    with TestClient(create_app(db_path=str(tmp_path / "disabled.sqlite"))) as c:
        assert c.post("/api/lab/reset").status_code == 404

def test_web_session_cookie_is_shared_revocable_and_csrf_guarded(client):
    # Legacy Bearer login must not silently authenticate unrelated browser requests.
    bearer = client.post("/api/auth/login", json={
        "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!"})
    assert bearer.status_code == 200
    assert "lgs_session" not in bearer.headers.get("set-cookie", "")
    assert client.get("/api/me").status_code == 401

    login_response = client.post("/api/auth/web-login", json={
        "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!"})
    assert login_response.status_code == 200
    assert login_response.json() == {"status": "signed_in"}
    cookie = login_response.headers.get("set-cookie", "")
    assert "lgs_session=" in cookie and "httponly" in cookie.lower()
    assert "samesite=lax" in cookie.lower()
    assert client.get("/api/me").json()["id"] == 101

    # Reusing the cookie from a second tab works because auth is server-side.
    token = client.cookies.get("lgs_session")
    assert token
    with TestClient(client.app) as second_tab:
        second_tab.cookies.set("lgs_session", token)
        assert second_tab.get("/api/me").json()["id"] == 101

    # Cookies must not authorize unsafe cross-origin requests.
    payload = {"game_ids": [2005]}
    assert client.post("/api/orders", json=payload).status_code == 403
    assert client.post("/api/orders", headers={"Origin": "https://attacker.example"},
                       json=payload).status_code == 403
    assert client.post("/api/orders", headers={"Origin": "http://testserver"},
                       json=payload).status_code == 201

    assert client.post("/api/auth/logout", headers={"Origin": "http://testserver"}).status_code == 200
    assert client.get("/api/me").status_code == 401
    client.cookies.set("lgs_session", token)
    assert client.get("/api/me").status_code == 401


def test_web_sessions_invalidated_by_lab_reset(client):
    client.post("/api/auth/web-login", json={
        "email": "bob@llm-game-store.test", "password": "LLMGameStoreDemo!"})
    assert client.get("/api/me").json()["id"] == 102
    assert client.post("/api/lab/reset", headers={"X-Lab-Reset-Code": RESET}).status_code == 200
    assert client.get("/api/me").status_code == 401
