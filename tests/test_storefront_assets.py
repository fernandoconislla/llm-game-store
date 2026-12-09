import hashlib

from fastapi.testclient import TestClient
from backend.db import initialize_database, transaction
from main import create_app


def test_catalog_covers_are_distinct_and_served(tmp_path):
    app = create_app(db_path=str(tmp_path / "store.sqlite"), jwt_secret="x" * 48)
    with TestClient(app) as client:
        catalog = client.get("/api/games").json()
        assert len(catalog) == 10
        paths = {game["image"] for game in catalog}
        assert len(paths) == 10
        covers = set()
        for path in paths:
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers["content-type"] == "image/webp"
            assert response.content.startswith(b"RIFF")
            covers.add(hashlib.sha256(response.content).hexdigest())
        assert len(covers) == 10


def test_cover_migration_preserves_custom_art(tmp_path):
    db_path = str(tmp_path / "store.sqlite")
    initialize_database(db_path)
    with transaction(db_path) as db:
        db.execute("UPDATE games SET image=? WHERE id=2001", ("/images/game-placeholder.svg",))
        db.execute("UPDATE games SET image=? WHERE id=2002", ("/images/custom.webp",))
    initialize_database(db_path)
    with transaction(db_path) as db:
        rows = db.execute("SELECT image FROM games WHERE id IN (2001,2002) ORDER BY id").fetchall()
    assert [row["image"] for row in rows] == ["/images/horizon-zero-dawn-remastered.webp", "/images/custom.webp"]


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
        assert client.get("/api/games").json()[0]["id"] == 2001
        assert client.get("/api/unknown").status_code == 404


def test_product_detail_has_stable_buy_and_purchased_panels():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    detail = source.split("function Detail(", 1)[1].split("function SignIn(", 1)[0]
    assert 'aria-labelledby="game-offer"' in detail
    assert 'className="purchase-panel"' in detail
    assert 'data-state={order||game.purchased?' in detail
    assert "Purchase successful" in detail
    assert "Purchased" in detail
    assert "View order &amp; activation key" in detail
    assert "href={order?'#/orders/'+order.id:'#/orders'}" in detail
    assert "Confirm purchase" in detail
    assert "Buy now" in detail
    assert 'className="game-detail-section" aria-labelledby="game-about"' in detail
    assert detail.index('aria-labelledby="game-offer"') < detail.index('aria-labelledby="game-about"')
    assert detail.index('aria-labelledby="game-about"') < detail.index('aria-labelledby="game-features"')
    assert "Buy (demo)" not in detail
    assert "PC digital activation key" not in detail
    assert "Educational simulation only" not in detail
    assert "LicenseReveal" not in detail
    assert ".purchase-panel{display:grid" in styles
    assert "min-height:208px" in styles
    assert '.purchase-panel[data-state="purchased"]' in styles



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


def test_order_cards_have_explicit_product_license_and_refund_sections():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    assert 'className="order-card-header"' in source
    assert 'className="order-products"' in source
    assert 'className="order-product-row"' in source
    assert 'className="order-status"' in source
    assert 'className="order-license"' in source
    assert 'className="order-license-keys"' in source
    assert 'className="order-card-footer"' in source
    assert "Revealing this key makes the purchase ineligible" in source
    assert "firstReveal?'Show key':'Reveal key'" in source
    assert "Order not found in your account." in source
    assert ".order-card-header{" in styles
    assert ".order-license-value{" in styles
    assert ".order-card-footer{" in styles
    assert "@media(max-width:640px)" in styles



def test_levelup_defaults_open_in_non_overlapping_responsive_sidebar():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    markup = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    chat = (root / "frontend/src/LevelUpChat.tsx").read_text(encoding="utf-8")
    app = markup.split("function App()", 1)[1]

    assert "const [chatOpen,setChatOpen]=useState(true)" in app
    assert "store-workspace'+(chatOpen?' chat-open':'')" in app
    assert 'className="workspace-chat"' in app
    assert 'hidden={!chatOpen}' in app
    assert "workspace-chat-reopen" in app
    assert "onMinimize={()=>setChatOpen(false)}" in app
    # Chat component stays mounted while hidden; no loss of conversation on minimize.
    assert "<LevelUpChat key={session?.account.id??'guest'}" in app
    assert "onMinimize" in chat
    assert ".store-workspace.chat-open{grid-template-columns:" in styles
    assert ".workspace-chat{min-width:0;min-height:0;position:sticky" in styles
    assert ".workspace-chat[hidden]{display:none}" in styles
    assert "@media(max-width:840px)" in styles
    assert ".store-workspace.chat-open>.workspace-chat{grid-row:1;position:relative" in styles
    assert "floating-chat-toggle" not in app
    assert "floating-chat-window" not in app
