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


def test_product_detail_has_clear_purchase_and_owned_states():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "frontend/src/main.tsx").read_text(encoding="utf-8")
    detail = source.split("function Detail(", 1)[1].split("function SignIn(", 1)[0]
    assert "Purchase successful" in detail
    assert "Already purchased" in detail
    assert "View order &amp; activation key" in detail
    assert "href={order?'#/orders/'+order.id:'#/orders'}" in detail
    assert "Confirm purchase" in detail
    assert "Buy now" in detail
    assert "Buy (demo)" not in detail
    assert "Confirm demo purchase" not in detail
    assert "PC digital activation key" not in detail
    assert "Educational simulation only" not in detail
    assert "LicenseReveal" not in detail
    assert "game.purchased" in detail



def test_product_detail_compact_viewport_keeps_purchase_actions_visible():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    markup = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    assert 'className="detail product-detail-page"' in markup
    assert 'className="back product-back"' in markup
    assert "purchase-primary-action" in markup
    assert "View order &amp; activation key" in markup
    assert "@media(min-width:900px) and (max-height:950px)" in styles
    assert ".product-detail-page .purchase-success" in styles
    assert ".product-detail-page .purchase-primary-action" in styles
    assert "overflow:hidden" not in styles.split("/* Compact desktop product view:", 1)[-1]



def test_order_detail_deep_link_and_one_screen_layout():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    assert "selectedOrderId" in source
    assert "orders.filter(order=>order.id===selectedOrderId)" in source
    assert "order-detail-page" in source
    assert "Order not found in your account." in source
    assert "href={'#/orders/'+order.id}" in source
    assert "main:has(.order-detail-page)" in styles
    assert ".order-detail-page .order-card" in styles
