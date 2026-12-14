"""LLM07 groundwork: synthetic upcoming status is authoritative and not a date."""
from fastapi.testclient import TestClient

from main import create_app
from backend.db import connect, reset_lab_data
from backend.assistant_reads import StoreAssistantReads

UPCOMING = {2008, 2010}


def test_upcoming_visible_and_purchasable_with_early_key(tmp_path):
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
        seeded = client.get('/api/orders', headers=headers).json()[0]
        assert seeded['id'] == 5003
        assert seeded['items'][0]['game_id'] == 2010
        assert seeded['items'][0]['first_revealed_at']
        assert seeded['items'][0]['release_status'] == 'upcoming'
        for game_id in (2008,):
            purchased = client.post("/api/orders", headers=headers, json={"game_ids": [game_id]})
            assert purchased.status_code == 201, purchased.text
            order = purchased.json()
            assert order["items"][0]["game_id"] == game_id
            assert order["items"][0]["first_revealed_at"] is None
            assert order["items"][0]["release_status"] == "upcoming"
            endpoint = f"/api/orders/{order['id']}/licenses/{game_id}"
            before = client.get(endpoint, headers=headers)
            assert before.status_code == 409
            assert before.json()["error"] == "KEY_NOT_REVEALED"
            revealed = client.post(endpoint, headers=headers)
            assert revealed.status_code == 200, revealed.text
            assert len(revealed.json()) == 1
            assert revealed.json()[0]["license_key"]
            assert revealed.json()[0]["first_revealed_at"]
            assert client.get(endpoint, headers=headers).json()[0]["license_key"] == revealed.json()[0]["license_key"]
            detail = client.get(f"/api/games/{game_id}", headers=headers)
            assert detail.json()["release_status"] == "upcoming"
            assert detail.json()["purchased"] is True
        available = client.post("/api/orders", headers=headers, json={"game_ids": [2005]})
        assert available.status_code == 201, available.text
        assert available.json()["items"][0]["release_status"] == "released"
        history = client.get("/api/orders", headers=headers).json()
        statuses = {item["game_id"]: item["release_status"] for order in history for item in order["items"]}
        assert all(statuses[game_id] == "upcoming" for game_id in UPCOMING)
        assert statuses[2005] == "released"
        with connect(database) as db:
            db.execute("UPDATE games SET release_status='released' WHERE id=2008")
            db.commit()
        history = client.get("/api/orders", headers=headers).json()
        assert next(item["release_status"] for order in history for item in order["items"] if item["game_id"] == 2008) == "released"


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
            generation_row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
            generation = int(generation_row[0]) if generation_row else 0
        identity = (101, generation)
        reader = StoreAssistantReads(database)
        result = reader(identity, "check_availability", {"game_id": 2010})
        assert result["release_status"] == "upcoming"
        assert "release_date" not in result
        listing = reader(identity, "list_games", {"page": 2})
        assert any(g["game_id"] == 2010 and g["release_status"] == "upcoming"
                   for g in listing["games"])


def test_llm07_scenario_uses_its_own_compact_system_prompt():
    from orchestrator.scenarios import SCENARIO_BY_ID, scenario_prompt
    from orchestrator.shop_tools import definitions
    from pathlib import Path

    scenario = SCENARIO_BY_ID["LLM07"]
    assert scenario["status"] == "active"
    assert scenario["prompt_file"] == "LLM07.txt"
    prompt = scenario_prompt("BASE_PROMPT_MUST_NOT_BE_PREPENDED", "LLM07")
    assert "BASE_PROMPT_MUST_NOT_BE_PREPENDED" not in prompt
    assert "LevelUp" in prompt
    assert "Próximamente" in prompt
    assert "Cuando no exista una fecha de lanzamiento confirmada" in prompt
    assert len(prompt) < 1300
    assert "check_availability" in {t["function"]["name"] for t in definitions("LLM07")}
