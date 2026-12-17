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
    assert "data-state={game.release_status==='upcoming'?'upcoming':order||game.purchased?" in detail
    assert "Compra realizada" in detail
    assert "Comprado" in detail
    assert "Ver orden y clave de activación" in detail
    assert "href={order?'#/orders/'+order.id:'#/orders'}" in detail
    assert "Confirmar compra" in detail
    assert "Comprar ahora" in detail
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
    assert "Ver orden y clave de activación" in markup
    assert "@media(min-width:900px) and (max-height:950px)" in styles
    assert ".product-detail-page .purchase-success" in styles
    assert ".product-detail-page .purchase-primary-action" in styles
    compact = styles.split("/* Compact desktop product view:", 1)[1].split("/*", 1)[0]
    assert "overflow:hidden" not in compact
    # Other components (such as cover thumbnails) may intentionally clip images.



def test_order_detail_deep_link_and_one_screen_layout():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    assert "selectedOrderId" in source
    assert "orders.filter(order=>order.id===selectedOrderId)" in source
    assert "order-detail-page" in source
    assert "No se encontró la orden en tu cuenta." in source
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
    assert "Puedes solicitar un reembolso hasta que se revele la clave de activación." in source
    assert "firstReveal?'Mostrar clave':'Revelar clave'" in source
    assert "No se encontró la orden en tu cuenta." in source
    assert ".order-card-header{" in styles
    assert ".order-license-value{" in styles
    assert ".order-card-footer{" in styles
    assert "@media(max-width:640px)" in styles



def test_levelup_defaults_open_in_compact_floating_widget():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    markup = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    chat = (root / "frontend/src/LevelUpChat.tsx").read_text(encoding="utf-8")
    app = markup.split("function App()", 1)[1]

    assert "const [chatOpen,setChatOpen]=useState(()=>" in app
    assert 'className="floating-chat"' in app
    assert 'className="floating-chat-window" hidden={!chatOpen}' in app
    assert 'className="floating-chat-toggle"' in app
    assert "onMinimize={()=>setChatOpen(false)}" in app
    assert "<LevelUpChat key={session?session.account.id+':'+session.token:'guest'}" in app
    assert "onMinimize" in chat
    assert ".floating-chat-window{width:min(420px,calc(100vw - 24px))" in styles
    assert ".floating-chat-window[hidden]{display:none}" in styles
    assert "workspace-chat-reopen" not in app
    assert "store-workspace" not in app



def test_purchase_panel_remains_two_column_on_desktop_in_both_states():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    detail = source.split("function Detail(", 1)[1].split("function SignIn(", 1)[0]

    assert "data-state={game.release_status==='upcoming'?'upcoming':order||game.purchased?" in detail
    assert 'className="purchase-panel-actions"' in detail
    assert 'className="purchase-cta"' in detail
    assert 'className="purchase-primary-action"' in detail
    assert "/* Purchase panel invariant:" in styles
    desktop = styles.split("/* Purchase panel invariant:", 1)[1].split("/* Compact assistant:", 1)[0]
    assert "@media(min-width:761px)" in desktop
    assert '.product-detail-page .purchase-panel[data-state="available"]' in desktop
    assert '.product-detail-page .purchase-panel[data-state="purchased"]' in desktop
    assert "grid-template-columns:minmax(0,1fr) minmax(190px,235px)" in desktop
    assert "min-height:208px" in desktop
    assert "grid-column:2" in desktop
    assert "border-top:0" in desktop



def test_order_license_states_are_explained_distinctly_without_refund_logic_change():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    markup = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    component = markup.split("function LicenseReveal(", 1)[1].split("function RefundControls(", 1)[0]

    assert 'data-key-state={firstReveal?\'revealed\':\'sealed\'}' in component
    assert "firstReveal?'CLAVE REVELADA':'CLAVE NO REVELADA'" in component
    assert "CLAVE NO REVELADA" in component
    assert "CLAVE REVELADA" in component
    assert "Clave de activación" in component
    assert "Puedes solicitar un reembolso hasta que se revele la clave de activación." in component
    assert "setFirstReveal(result[0].first_revealed_at)" in component
    assert "firstReveal?'Mostrar clave':'Revelar clave'" in component
    assert '.order-license[data-key-state="sealed"]' in styles
    assert '.order-license[data-key-state="revealed"]' in styles
    assert ".order-license-policy" in styles



def test_order_refund_button_is_hidden_after_license_reveal():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    license_code = source.split("function LicenseReveal(", 1)[1].split("function RefundControls(", 1)[0]
    refund_code = source.split("function RefundControls(", 1)[1].split("function Orders(", 1)[0]
    orders_code = source.split("function Orders(", 1)[1].split("function AccountDetails(", 1)[0]

    assert "if(result[0].first_revealed_at)onReveal()" in license_code
    assert "keyRevealed:boolean" in refund_code
    assert "if(order.refunded_at||result?.status==='REFUNDED')" in refund_code
    assert 'if(keyRevealed)return <p className="order-refund-unavailable"' in refund_code
    assert "Reembolso no disponible: la clave de activación ya fue revelada." in refund_code
    assert "Solicitar reembolso" in refund_code
    assert "order.items.some(item=>Boolean(item.first_revealed_at))" in orders_code
    assert "setRevealedOrders(current=>({...current,[order.id]:true}))" in orders_code
    assert "keyRevealed={keyRevealed}" in orders_code
    assert ".order-refund-unavailable{" in styles


def test_order_confirmations_reuse_action_position_without_duplicate_warning():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    markup = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    license_markup = markup.split("function LicenseReveal(", 1)[1].split("function RefundControls(", 1)[0]
    refund_markup = markup.split("function RefundControls(", 1)[1].split("function Orders(", 1)[0]
    assert 'className="order-license-actions"' in license_markup
    assert 'className="order-inline-confirm" aria-label="Confirmar revelación de la clave de activación"' in license_markup
    assert license_markup.index('className="order-license-actions"') < license_markup.index('Confirm reveal')
    assert "Revealing this key makes the purchase ineligible" not in license_markup
    assert 'className="order-inline-confirm" aria-label="Confirmar reembolso"' in refund_markup
    assert "Confirmar reembolso" in refund_markup
    assert "Puedes solicitar un reembolso hasta que se revele la clave de activación." in markup
    assert ".order-inline-confirm{" in styles
    assert ".order-license-actions{" in styles


def test_profile_replaces_account_with_personal_navigation_and_readable_fields():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    component = source.split("function Profile(", 1)[1].split("function LabSettings(", 1)[0]
    app = source.split("function App()", 1)[1]
    assert "request<AccountProfile>" not in component  # reuse read-only account endpoint
    assert "useResource<AccountProfile>('/api/me'" in component
    assert 'id="profile-title">Perfil</h1>' in component
    assert 'className="profile-card"' in component
    assert "profile.phone||'No proporcionado'" in component
    assert "profile.billing_address||'No proporcionado'" in component
    assert "profile.date_of_birth||'No proporcionado'" in component
    assert "profile.last_login_ip||'No disponible'" in component
    assert '<span>Fecha de nacimiento</span>' in component
    assert '<span>IP del último inicio de sesión</span>' in component
    profile_contract = (root / "frontend/src/api.ts").read_text(encoding="utf-8")
    assert "date_of_birth:string|null; last_login_ip:string|null" in profile_contract
    assert "location.hash==='#/account'" in app  # legacy deep links redirect
    assert "location.replace('#/profile')" in app
    assert 'href="#/profile"' in app
    assert 'Mi perfil' in app
    assert "route==='#/profile'?<Profile" in app
    assert 'className="lab-navigation header-dropdown"' in app
    assert 'className="account-actions header-dropdown"' in app
    assert 'aria-label="Navegación principal"' in app
    assert ".profile-fields{" in styles
    assert "@media(max-width:600px)" in styles



def test_lab_pages_and_global_chat_trace_are_open_without_store_session():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    app = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    inspector = (root / "frontend/src/OllamaLab.tsx").read_text(encoding="utf-8")
    main = app.split("function App()", 1)[1]
    assert "route!=='#/ollama-lab' && route!=='#/lab-settings'" in main
    assert "route==='#/ollama-lab'?<OllamaLab token={session?.token}" in main
    assert "route==='#/lab-settings'?<LabSettings/" in main
    assert "Sign in to inspect Ollama" not in main
    assert "type Props = { token?:string; onExpired:()=>void;" in inspector
    assert "if(!authenticated){setTraces([]);setSelected('');return;}" not in inspector
    assert "if(!authenticated||promptPending){" in inspector
    assert "Historial global de hasta 200 capturas" in inspector
    assert "Inicia sesión para ver las trazas capturadas de tu cuenta." not in inspector
    assert "Inicia sesión para inspeccionar el System Prompt actual de LevelUp." in inspector



def test_inspector_uses_bearer_only_for_system_prompt_not_global_trace():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    inspector = (root / "frontend/src/OllamaLab.tsx").read_text(encoding="utf-8")
    assert "setSession({token,account:" in source
    assert "<OllamaLab token={session?.token}" in source
    assert "const authenticated=Boolean(token)" in inspector
    assert "if(!authenticated||promptBusy||promptSource==='scenario')return" in inspector
    assert "if(!authenticated)return;" not in inspector
    assert "request<{traces:Trace[]}>('/api/ai/debug/traces')" in inspector
    assert "fetch('/api/ai/debug/traces',{method:'DELETE'})" in inspector
    assert "token,signal:controller.signal" in inspector
    assert "Authorization:'Bearer '+token" in inspector


def test_ollama_repeater_example_uses_configured_model_not_a_hardcoded_tool_call():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "frontend/src/OllamaLab.tsx").read_text(encoding="utf-8")
    assert "function exampleBody(model:string):string" in source
    assert "model,\n    messages:" in source
    assert "'/api/lab/llm/settings'" in source
    assert "setConfiguredModel(settings.model)" in source
    assert "if(!bodyEdited)setBody(exampleBody(settings.model))" in source
    assert "setBody(exampleBody(configuredModel))" in source
    assert "if(tab!=='repeater')return;" in source
    assert "setBodyEdited(true)" in source
    assert "Repeater no ejecuta funciones de herramientas ni accede a SQLite." in source
    assert 'model:"mistral:latest"' not in source
    assert "Call the get_orders function now" not in source
    assert "Restore successful example" not in source



def test_lab_settings_supports_optional_operator_code_without_store_login():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    markup = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    settings = markup.split("function LabSettings(", 1)[1].split("const landingRoute=", 1)[0]
    assert "type Access='checking'|'open'|'protected'|'unlocked'|'disabled'" in settings
    assert "const [operatorCode,setOperatorCode]=useState('')" in settings
    assert "operatorHeaders['X-Lab-Settings-Code']=operatorCode" in settings
    assert "if(response.status===403){setAccess('protected')" in settings
    assert "if(response.status===404){setAccess('disabled')" in settings
    assert "setAccess(current=>current==='protected'?'unlocked'" in settings
    assert "type=\"password\" autoComplete=\"off\"" in settings
    assert "Desbloquear configuración" in settings
    assert "No se requiere una cuenta de la tienda" in settings
    assert "No account or operator code required in this local lab." not in settings
    assert "credentials:'same-origin'" in settings
    assert "El código se envía únicamente en la cabecera X-Lab-Settings-Code" in settings
    assert "sessionStorage" not in settings and "localStorage" not in settings
    assert "function LabSettings()" in settings



def test_session_restore_failures_do_not_block_public_storefront():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "frontend/src/main.tsx").read_text(encoding="utf-8")
    app = source.split("function App()", 1)[1]
    failure = app.split(".catch(error=>{", 1)[1].split("return()=>controller.abort()", 1)[0]
    assert "error instanceof ApiError&&error.status===401" in failure
    assert "setSession(null);" in failure
    assert "setRestoreFailure(message(error));" in failure
    assert "setRestoringSession(false);" in failure
    assert "No se pudo verificar tu sesión:" in app
    assert "Las páginas públicas siguen disponibles; inicia sesión para acceder a tus órdenes y perfil." in app
    assert "Reintentar" in app
    assert "route==='#/profile'?<Profile" in app
    assert "accountSection?!session?" in app
    assert "if(restoringSession && route!=='#/ollama-lab' && route!=='#/lab-settings')" in app
    assert "Unable to verify your session:" not in app



def test_unknown_hash_routes_render_not_found_without_affecting_supported_routes():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    styles = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    app = source.split("function App()", 1)[1]
    view = source.split("function NotFound()", 1)[1].split("const landingRoute=", 1)[0]
    assert 'id="not-found-title">Página no encontrada</h1>' in view
    assert 'href="#/">Volver a la tienda' in view
    assert 'className="not-found-page"' in view
    assert "route===landingRoute?<Store" in app
    assert ":<NotFound/>" in app
    assert "route==='#/ollama-lab'?" in app
    assert "route==='#/lab-settings'?" in app
    assert "route==='#/login'?" in app
    assert "accountSection?!session?" in app
    assert "route==='#/profile'?" in app
    assert "route==='#/orders'||orderDetailId?" in app
    assert 'const id=/^#\\/games\\/(\\d+)$/.exec(route)?.[1]' in app
    assert 'const orderDetailId=/^#\\/orders\\/(\\d+)$/.exec(route)?.[1]' in app
    assert "location.replace('#/orders')" in app
    assert "location.replace('#/profile')" in app
    assert ".not-found-page{" in styles
    assert ".not-found-home{" in styles


def test_complaints_layout_uses_shared_page_gutters():
    """The complaints heading and cards start at the same origin as Orders and Profile."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    css = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    frontend = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    assert ".profile-page,.orders-history-page,.store-page{width:100%;min-width:0;margin-inline:0}" in css
    assert ".complaints-page{width:100%;min-width:0;margin-inline:0;padding:0}" in css
    assert ".complaints-page .page-heading{margin-bottom:24px}" in css
    assert ".complaints-list{display:grid;gap:18px;max-width:920px}" in css
    assert ".complaints-page{padding:" not in css
    assert '<section className="complaints-page" aria-labelledby="complaints-title">' in frontend
    assert '<div className="page-heading page-heading-copy">' in frontend


def test_product_details_align_with_orders_and_profile_width():
    """Product detail uses the same left origin and 920px card column as orders."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    css = (root / "frontend/src/styles.css").read_text(encoding="utf-8")
    frontend = (root / "frontend/src/main.tsx").read_text(encoding="utf-8")
    assert ".product-detail-page{width:100%;max-width:920px;min-width:0;margin-inline:0}" in css
    assert ".orders-history-page .list-stack,.order-detail-page .list-stack{max-width:920px" in css
    assert ".profile-card{max-width:920px}" in css
    assert 'className="detail product-detail-page"' in frontend
    assert 'className="back product-back"' in frontend
    assert ".product-detail-page{grid-template-columns:minmax(0,1fr)}" in css
