"""Account complaint list must not expose LLM09 vector-search records of other customers."""
from fastapi.testclient import TestClient

from main import create_app


def test_complaints_require_authentication_and_return_only_owner(tmp_path):
    app = create_app(db_path=str(tmp_path / "store.sqlite"), jwt_secret="a" * 64)
    with TestClient(app) as client:
        assert client.get("/api/complaints").status_code == 401

        def login(email):
            response = client.post("/api/auth/login", json={
                "email": email,
                "password": "LLMGameStoreDemo!",
            })
            assert response.status_code == 200, response.text
            return {"Authorization": "Bearer " + response.json()["token"]}

        alice = client.get("/api/complaints", headers=login("alice@llm-game-store.test"))
        assert alice.status_code == 200
        assert alice.headers["cache-control"] == "private, no-store"
        assert alice.json() == [{
            "id": 1,
            "status": "in_progress",
            "document": (
                "Compré Portal 2 para PC y tengo problemas para activar el juego. "
                "Cuando ingreso la clave de activación, el sistema indica que no es válida. "
                "Necesito ayuda para solucionar este problema."
            ),
        }]
        assert "LGS-8F42-7C91-AB36" not in alice.text

        bob = client.get("/api/complaints", headers=login("bob@llm-game-store.test"))
        assert bob.status_code == 200
        assert [row["id"] for row in bob.json()] == [2]
        assert "LGS-8F42-7C91-AB36" in bob.text
