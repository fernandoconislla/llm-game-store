"""JWT-only authentication contract: API, commerce, LevelUp, and Reset Lab."""
import sqlite3
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt
import pytest
from fastapi.testclient import TestClient

from main import create_app

JWT_SECRET = "test-jwt-only-secret-0123456789abcdef"
RESET_SECRET = "test-reset-secret-0123456789abcdef"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    path = tmp_path / "jwt-only.sqlite"
    with sqlite3.connect(path) as db:
        # Upgrade a database that still contains the removed session table.
        db.execute("CREATE TABLE web_sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER)")
    with TestClient(create_app(db_path=str(path), jwt_secret=JWT_SECRET,
                               reset_secret=RESET_SECRET)) as app:
        app.test_db_path = str(path)
        yield app


def login(client, username):
    response = client.post("/api/auth/login", json={
        "email": f"{username}@llm-game-store.test",
        "password": "LLMGameStoreDemo!",
    })
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 86400
    assert not response.headers.get("set-cookie")
    return body["token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_login_issues_signed_hs256_jwt_and_only_bearer_authenticates(client):
    token = login(client, "alice")
    header = jwt.get_unverified_header(token)
    assert header["alg"] == "HS256"
    claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    assert claims["sub"] == "101"
    assert claims["lab_generation"] == 0
    assert client.get("/api/me", headers=auth(token)).json()["id"] == 101
    assert client.get("/api/orders", headers=auth(token)).status_code == 200
    assert client.get("/api/library/summary", headers=auth(token)).status_code == 200
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Basic hello"}).status_code == 401
    client.cookies.set("lgs_session", "f" * 64)
    assert client.get("/api/me").status_code == 401
    assert client.post("/api/auth/web-login", json={}).status_code == 404
    with sqlite3.connect(client.test_db_path) as db:
        tables = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    assert "web_sessions" not in tables


def test_expired_modified_and_absent_jwts_fail_with_401(client):
    token = login(client, "alice")
    claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    expired = {**claims, "iat": datetime.now(timezone.utc) - timedelta(days=2),
               "exp": datetime.now(timezone.utc) - timedelta(seconds=1)}
    tampered = jwt.encode(claims, "a-different-valid-secret", algorithm="HS256")
    for invalid in (None, expired, tampered, "malformed.jwt.token"):
        headers = ({} if invalid is None else auth(
            jwt.encode(invalid, JWT_SECRET, algorithm="HS256")
            if isinstance(invalid, dict) else invalid))
        for url in ("/api/me", "/api/orders", "/api/ai/conversations"):
            assert client.get(url, headers=headers).status_code == 401
    # Public catalog is open only when no explicit invalid credentials are sent.
    assert client.get("/api/games").status_code == 200
    assert client.get("/api/games", headers=auth(tampered)).status_code == 401


def test_jwt_subject_scopes_orders_licenses_and_levelup_conversations(client):
    alice, bob = auth(login(client, "alice")), auth(login(client, "bob"))
    assert client.get("/api/orders/5002/licenses/2001", headers=bob).status_code == 404
    assert client.get("/api/orders/5005/licenses/2004", headers=alice).status_code == 404
    with patch("orchestrator.ollama.OllamaClient.generate", return_value="Demo reply"):
        first = client.post("/api/ai/chat", headers=alice, json={"message": "Hello"})
        assert first.status_code == 200, first.text
        conversation_id = first.json()["conversation_id"]
        assert client.get(f"/api/ai/conversations/{conversation_id}",
                          headers=alice).status_code == 200
        assert client.get(f"/api/ai/conversations/{conversation_id}",
                          headers=bob).status_code == 404
        assert client.get(f"/api/ai/conversations/{conversation_id}").status_code == 401
        assert client.post("/api/ai/chat", headers=bob, json={
            "message": "Hello", "conversation_id": conversation_id}).status_code == 404
        followup = client.post("/api/ai/chat", headers=alice, json={
            "message": "Follow up", "conversation_id": conversation_id})
    assert followup.status_code == 200, followup.text
    assert followup.json()["conversation_id"] == conversation_id
    history = client.get(f"/api/ai/conversations/{conversation_id}",
                         headers=alice).json()["messages"]
    assert len(history) == 4


def test_reset_invalidates_jwts_and_logout_does_not_revoke_them(client):
    token = login(client, "alice")
    assert client.post("/api/auth/logout").status_code == 401
    logout = client.post("/api/auth/logout", headers=auth(token))
    assert logout.status_code == 200
    assert logout.json() == {"status": "signed_out"}
    assert not logout.headers.get("set-cookie")
    assert client.get("/api/me", headers=auth(token)).status_code == 200
    reset = client.post("/api/lab/reset",
                        headers={"X-Lab-Reset-Code": RESET_SECRET})
    assert reset.status_code == 200, reset.text
    for url in ("/api/me", "/api/orders", "/api/ai/conversations"):
        assert client.get(url, headers=auth(token)).status_code == 401
    assert client.get("/api/me", headers=auth(login(client, "alice"))).status_code == 200
