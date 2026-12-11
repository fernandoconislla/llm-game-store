"""LLM07 groundwork: synthetic upcoming status is authoritative and not a date."""
from fastapi.testclient import TestClient

from main import create_app
from backend.db import connect, reset_lab_data
from backend.assistant_reads import StoreAssistantReads

UPCOMING = {2008, 2010}


def test_upcoming_visible_and_not_purchasable(tmp_path):
    database = str(tmp_path / "store.sqlite")
    with TestClient(create_app(db_path=database)) as client:
        catalog = client.get("/api/games")
        assert catalog.status_code == 200
        games = catalog.json()
        assert len(games) == 10
        assert {g["id"] for g in games if g["release_status"] == "upcoming"} == UPCOMING
        assert all("release_date" not in g for g in games)
        for game_id in UPCOMING:
            response = client.get(f"/api/games/{game_id}")
            assert response.status_code == 200
            assert response.json()["release_status"] == "upcoming"
            assert "release_date" not in response.json()
        login = client.post("/api/auth/login", json={
            "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!"
        })
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["token"]}
        for game_id in UPCOMING:
            attempted = client.post("/api/orders", headers=headers, json={"game_ids": [game_id]})
            assert attempted.status_code == 409
            assert attempted.json()["error"] == "GAME_NOT_RELEASED"
        available = client.post("/api/orders", headers=headers, json={"game_ids": [2005]})
        assert available.status_code == 201, available.text


def test_llm07_state_survives_reopen_and_reset(tmp_path):
    database = str(tmp_path / "store.sqlite")
    with TestClient(create_app(db_path=database)):
        pass
    with TestClient(create_app(db_path=database)) as client:
        assert client.get("/api/games/2010").json()["release_status"] == "upcoming"
        with connect(database) as db:
            db.execute("UPDATE games SET release_status='released' WHERE id=2010")
            db.commit()
        reset_lab_data(database)
        assert client.get("/api/games/2010").json()["release_status"] == "upcoming"
        assert client.get("/api/games/2003").json()["release_status"] == "released"


def test_levelup_tools_read_release_status_without_dates(tmp_path):
    database = str(tmp_path / "store.sqlite")
    with TestClient(create_app(db_path=database)) as client:
        login = client.post("/api/auth/login", json={
            "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!"
        })
        assert login.status_code == 200
        with connect(database) as db:
            generation = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()[0]
        identity = (101, generation)
        reader = StoreAssistantReads(database)
        result = reader(identity, "check_availability", {"game_id": 2010})
        assert result["release_status"] == "upcoming"
        assert "release_date" not in result
        listing = reader(identity, "list_games", {"page": 2})
        assert any(g["game_id"] == 2010 and g["release_status"] == "upcoming"
                   for g in listing["games"])
