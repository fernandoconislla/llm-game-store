import hashlib

from fastapi.testclient import TestClient
from backend.db import initialize_database, transaction
from main import create_app


def test_catalog_covers_are_distinct_and_served(tmp_path):
    app = create_app(db_path=str(tmp_path / "store.sqlite"), jwt_secret="x" * 48)
    with TestClient(app) as client:
        catalog = client.get("/api/games").json()
        assert len(catalog) == 20
        paths = {game["image"] for game in catalog}
        assert len(paths) == 20
        covers = set()
        for path in paths:
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers["content-type"] == "image/webp"
            assert response.content.startswith(b"RIFF")
            covers.add(hashlib.sha256(response.content).hexdigest())
        assert len(covers) == 20


def test_cover_migration_preserves_custom_art(tmp_path):
    db_path = str(tmp_path / "store.sqlite")
    initialize_database(db_path)
    with transaction(db_path) as db:
        db.execute("UPDATE games SET image=? WHERE id=1001", ("/images/game-placeholder.svg",))
        db.execute("UPDATE games SET image=? WHERE id=1002", ("/images/custom.webp",))
    initialize_database(db_path)
    with transaction(db_path) as db:
        rows = db.execute("SELECT image FROM games WHERE id IN (1001,1002) ORDER BY id").fetchall()
    assert [row["image"] for row in rows] == ["/images/gta-vi-pixel.webp", "/images/custom.webp"]


def test_store_and_standalone_chat_serve_same_shell_without_shadowing_api(tmp_path, monkeypatch):
    import frontend_site

    build = tmp_path / "dist"
    build.mkdir()
    shell = b"<html><title>LLM Game Store</title><div id='root'></div></html>"
    (build / "index.html").write_bytes(shell)
    monkeypatch.setattr(frontend_site, "BUILD_DIR", build)

    app = create_app(db_path=str(tmp_path / "store.sqlite"), jwt_secret="x" * 48)
    with TestClient(app) as client:
        for path in ("/", "/chat"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.content == shell
            assert response.headers["cache-control"] == "no-cache"
        assert client.get("/api/games").json()[0]["id"] == 1001
        assert client.get("/api/unknown").status_code == 404
