import pytest
import jwt
from fastapi.testclient import TestClient
from backend.main import create_app

SECRET = "test-only-signing-key-0123456789abcdef"
RESET = "test-only-reset-secret-0123456789abcdef"

@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(db_path=str(tmp_path / "store.sqlite"),
                               jwt_secret=SECRET, reset_secret=RESET)) as c:
        yield c

def login(c, user="alice"):
    response = c.post("/api/auth/login", json={
        "email": f"{user}@sima-store.test", "password": "SimaStoreDemo!"})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}

def test_catalog_and_docs(client):
    games = client.get("/api/games").json()
    assert len(games) == 20
    assert all(not g["purchased"] for g in games)
    assert client.get("/api/games/1001").json()["offers"]
    assert client.get("/api/games?q=Grand").json()[0]["id"] == 1001
    assert client.get(games[0]["image"]).status_code == 200
    paths = client.get("/api/openapi.json").json()["paths"]
    assert len(paths) == 6
    assert sum(len(methods) for methods in paths.values()) == 7
    assert "/api/auth/register" not in paths
    assert client.post("/api/auth/register", json={}).status_code == 404

def test_account_isolation(client):
    alice, bob = login(client), login(client, "bob")
    assert client.get("/api/me", headers=alice).json()["id"] == 101
    assert client.get("/api/me", headers=bob).json()["id"] == 102
    assert [x["id"] for x in client.get("/api/orders", headers=alice).json()] == [5001]
    assert [x["id"] for x in client.get("/api/orders", headers=bob).json()] == [5003]
    a = client.get("/api/library", headers=alice).json()
    b = client.get("/api/library", headers=bob).json()
    assert a[0]["game_id"] == 1001 and b[0]["game_id"] == 1004
    assert a[0]["license_key"] != b[0]["license_key"]

@pytest.mark.parametrize("path", ["/api/me", "/api/orders", "/api/library"])
def test_auth_required(client, path):
    assert client.get(path).status_code == 401

def test_invalid_credentials_and_legacy_key(client):
    assert client.post("/api/auth/login", json={"email":"alice@sima-store.test","password":"wrong"}).status_code == 401
    from datetime import datetime, timedelta, timezone
    bad = jwt.encode({"sub":"102","exp":datetime.now(timezone.utc)+timedelta(hours=1)},
                     "SIMA_STORE_SECRET", algorithm="HS256")
    assert client.get("/api/me", headers={"Authorization":"Bearer "+bad}).status_code == 401
    assert client.get("/api/games", headers={"Authorization":"Bearer bad"}).status_code == 401

def test_checkout_and_stock(client):
    alice, bob = login(client), login(client, "bob")
    stock = client.get("/api/games/1005").json()["offers"][0]["available"]
    purchase = client.post("/api/orders", headers=alice, json={"game_ids":[1005]})
    assert purchase.status_code == 201, purchase.text
    assert purchase.json()["total"] == 29.9
    assert client.get("/api/games/1005", headers=alice).json()["purchased"]
    assert not client.get("/api/games/1005", headers=bob).json()["purchased"]
    assert client.get("/api/games/1005").json()["offers"][0]["available"] == stock - 1
    assert client.post("/api/orders", headers=alice, json={"game_ids":[1005]}).status_code == 409
    assert any(x["game_id"] == 1005 for x in client.get("/api/library", headers=alice).json())
    assert not any(x["game_id"] == 1005 for x in client.get("/api/library", headers=bob).json())

@pytest.mark.parametrize("payload", [{"game_ids":[True]}, {"game_ids":[1005,1005]}, {"game_ids":[1005],"total":0}, {"game_ids":[]}])
def test_invalid_checkout(client, payload):
    assert client.post("/api/orders", headers=login(client), json=payload).status_code == 400

def test_reset(client):
    alice = login(client)
    assert client.post("/api/orders", headers=alice, json={"game_ids":[1005]}).status_code == 201
    assert client.post("/api/lab/reset").status_code == 403
    assert client.post("/api/lab/reset",headers={"X-Lab-Reset-Code":RESET}).status_code == 200
    assert client.get("/api/me",headers=alice).status_code == 401
    assert len(client.get("/api/orders",headers=login(client)).json()) == 1

def test_reset_disabled_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("LAB_RESET_SECRET", raising=False)
    with TestClient(create_app(db_path=str(tmp_path / "disabled.sqlite"))) as c:
        assert c.post("/api/lab/reset").status_code == 404
