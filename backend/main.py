"""LLM Game Store commercial API. Optional external routers are injected at composition time."""

import os
import secrets
import hmac
import hashlib
import time
from urllib.parse import urlsplit
import logging
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Path as ApiPath, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles

from .db import connect, current_reset_generation, initialize_database, reset_lab_data, transaction
from .demo_data import GAME_DETAILS
from .demo_examples import (ALICE_CATALOG_EXAMPLE, ALICE_GAME_DETAIL_EXAMPLE,
                            ALICE_LIBRARY_EXAMPLE, ALICE_LOGIN_EXAMPLE,
                            ALICE_NEW_ORDER_EXAMPLE, ALICE_ORDERS_EXAMPLE,
                            ALICE_PROFILE_EXAMPLE)
from .models import (CreateOrderRequest, Error, Game, GameDetail, IssuedLicense, LibraryItem, LibrarySummary,
                     LoginRequest, Order, RefundState, Token, UserProfile)
from .refunds import refund_order, refund_status
from .security import check_password, make_license_key, make_token, parse_token

IMAGES_PATH = Path(__file__).resolve().parent.parent / "public" / "images"
BRAND_PATH = Path(__file__).resolve().parent.parent / "public" / "brand"
BEARER = HTTPBearer(auto_error=False, bearerFormat="JWT")
SESSION_COOKIE = "lgs_session"
SESSION_TTL_SECONDS = 86400
ERRORS = {400: {"model": Error}, 401: {"model": Error}, 404: {"model": Error}, 409: {"model": Error}}


class StoreError(Exception):
    def __init__(self, code: int, error: str, message: str):
        self.code, self.error, self.message = code, error, message


def fail(code: int, error: str, message: str):
    raise StoreError(code, error, message)


def card(row: sqlite3.Row, *, purchased: bool = False) -> dict:
    return dict(id=row["id"], title=row["title"], price=row["price_cents"]/100,
                currency="USD", image=row["image"], purchased=purchased)


def read_order(db: sqlite3.Connection, order_id: int) -> dict:
    order = db.execute("SELECT id,total_cents,created_at,refunded_at FROM orders WHERE id=?", (order_id,)).fetchone()
    rows = db.execute("SELECT game_id,title,price_cents,platform,first_revealed_at FROM order_items WHERE order_id=? ORDER BY id",
                      (order_id,)).fetchall()
    return dict(id=order["id"], total=order["total_cents"]/100, currency="USD",
                created_at=order["created_at"], refunded_at=order["refunded_at"],
                items=[dict(game_id=x["game_id"],title=x["title"],price=x["price_cents"]/100,
                            platform=x["platform"],first_revealed_at=x["first_revealed_at"]) for x in rows])


def create_app(*, db_path: str | None = None, jwt_secret: str | None = None,
               seed_demo_data: bool | None = None, reset_secret: str | None = None,
               extra_router_factory=None, extra_startup=None) -> FastAPI:
    db_file = db_path or os.environ.get("SQLITE_PATH", "./data/llm-game-store.sqlite")
    secret = jwt_secret if jwt_secret is not None else (os.environ.get("JWT_SECRET") or secrets.token_urlsafe(48))
    seed = seed_demo_data if seed_demo_data is not None else os.environ.get("SEED_DEMO_DATA", "true").lower() != "false"
    reset_code = reset_secret if reset_secret is not None else os.environ.get("LAB_RESET_SECRET", "")
    if reset_code and len(reset_code) < 32:
        raise RuntimeError("LAB_RESET_SECRET must have at least 32 characters")

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if len(secret) < 32 or secret.startswith("REPLACE_WITH_"):
            raise RuntimeError("JWT signing key must be at least 32 characters long")
        initialize_database(db_file, seed_demo_data=seed)
        if extra_startup is not None:
            extra_startup()
        yield

    app = FastAPI(
        title="LLM Game Store API", version="0.1.0",
        description="LLM Game Store demo backend: twenty games, Alice and Bob, and fictional purchases. For educational use only.",
        docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json",
        lifespan=lifespan,
        openapi_tags=[
            {"name": "Authentication", "description": "Sign in with a seeded demo account"},
            {"name": "Account", "description": "Authenticated account profile"},
            {"name": "Games", "description": "Game catalog, search and details"},
            {"name": "Orders", "description": "Demo checkout and order history"},
            {"name": "Library", "description": "Owned games and demo activation keys"},
        ],
    )
    app.openapi_version = "3.1.0"

    @app.exception_handler(StoreError)
    async def store_error(_request: Request, exc: StoreError):
        return JSONResponse(status_code=exc.code, content={"error": exc.error, "message": exc.message})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError):
        return JSONResponse(status_code=400,
                            content={"error": "VALIDATION_ERROR", "message": "Invalid request data"})

    def cookie_secure(request: Request) -> bool:
        setting = os.getenv("SESSION_COOKIE_SECURE", "auto").lower()
        return setting == "true" or (setting != "false" and request.url.scheme == "https")

    def check_cookie_origin(request: Request) -> None:
        if request.method in {"GET", "HEAD", "OPTIONS"}:
            return
        if request.headers.get("sec-fetch-site", "").lower() == "cross-site":
            fail(403, "CSRF_FORBIDDEN", "Cross-site request rejected")
        origin = request.headers.get("origin")
        if not origin:
            fail(403, "CSRF_FORBIDDEN", "Origin required for cookie-authenticated writes")
        parsed = urlsplit(origin)
        # For HTTPS terminated upstream, SESSION_COOKIE_SECURE=true signals the
        # external HTTPS origin even when the internal ASGI connection is HTTP.
        expected_scheme = ("https" if os.getenv("SESSION_COOKIE_SECURE", "auto").lower() == "true"
                           else request.url.scheme)
        if parsed.scheme != expected_scheme or parsed.netloc.lower() != request.headers.get("host", "").lower():
            fail(403, "CSRF_FORBIDDEN", "Origin mismatch")

    def session_identity(request: Request, credentials: HTTPAuthorizationCredentials | None) -> int:
        # Existing Bearer clients remain supported. Browser sessions use opaque cookies.
        if credentials is not None:
            user_id = parse_token(credentials.credentials, secret,
                                  expected_generation=current_reset_generation(db_file))
            if user_id is None:
                fail(401, "UNAUTHORIZED", "Sign in to continue")
            return user_id
        token = request.cookies.get(SESSION_COOKIE)
        if not token or len(token) != 64 or any(x not in "0123456789abcdef" for x in token):
            fail(401, "UNAUTHORIZED", "Sign in to continue")
        digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        with closing(connect(db_file)) as db:
            row = db.execute("SELECT user_id FROM web_sessions WHERE token_hash=? AND expires_at>?",
                             (digest, int(time.time()))).fetchone()
        if row is None:
            fail(401, "UNAUTHORIZED", "Session expired or revoked")
        check_cookie_origin(request)
        return int(row["user_id"])

    def get_user(
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)],
    ) -> sqlite3.Row:
        user_id = session_identity(request, credentials)
        with closing(connect(db_file)) as db:
            row = db.execute("""SELECT id,name,email,phone,billing_address,date_of_birth,
                                last_login_ip FROM users WHERE id=?""", (user_id,)).fetchone()
        if not row:
            fail(401, "UNAUTHORIZED", "User not found")
        return row

    def optional_user(
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)],
    ) -> sqlite3.Row | None:
        # Explicit invalid Bearer credentials must still be rejected.
        if credentials is not None or "authorization" in request.headers:
            return get_user(request, credentials)
        # A stale browser cookie must not make the public catalog inaccessible.
        # Protected routes still use get_user and return HTTP 401.
        if SESSION_COOKIE not in request.cookies:
            return None
        try:
            return get_user(request, credentials)
        except HTTPException as exc:
            if exc.status_code == 401:
                return None
            raise

    app.mount("/images", StaticFiles(directory=IMAGES_PATH), name="images")
    app.mount("/brand", StaticFiles(directory=BRAND_PATH, html=True), name="brand")


    # Administrative operation, disabled unless a local operator configures a secret.
    @app.post("/api/lab/reset", include_in_schema=False)
    def reset_lab(x_lab_reset_code: Annotated[str | None, Header()] = None):
        if not reset_code:
            fail(404, "NOT_FOUND", "Not found")
        if not x_lab_reset_code or not hmac.compare_digest(
                x_lab_reset_code.encode("utf-8"), reset_code.encode("utf-8")):
            fail(403, "LAB_RESET_FORBIDDEN", "Invalid lab reset code")
        try:
            reset_lab_data(db_file)
        except Exception:
            logging.getLogger("llm_game_store.lab").exception("Lab reset failed")
            fail(500, "LAB_RESET_FAILED", "Could not restore demo data")
        return {"status": "reset", "message": "Demo lab data restored"}

    def authenticate_credentials(data: LoginRequest):
        with closing(connect(db_file)) as db:
            user = db.execute("SELECT id,email,password_hash FROM users WHERE email=?",
                              (str(data.email).strip().lower(),)).fetchone()
        if not user or not check_password(data.password, user["password_hash"]):
            fail(401, "INVALID_CREDENTIALS", "Invalid email or password")
        return user

    @app.post("/api/auth/login", response_model=Token,
              tags=["Authentication"], summary="Sign in",
              description="Returns a JWT valid for 24 hours. Demo users: alice@llm-game-store.test and bob@llm-game-store.test.",
              responses={400: ERRORS[400],401: ERRORS[401]},
              openapi_extra={"requestBody": {"content": {"application/json": {
                  "example": ALICE_LOGIN_EXAMPLE}}}})
    def login(data: LoginRequest):
        # Explicit legacy API endpoint: no browser cookie side effects.
        user = authenticate_credentials(data)
        return dict(token=make_token(user["id"],user["email"],secret,
                           generation=current_reset_generation(db_file)),token_type="Bearer",expires_in=86400)

    @app.post("/api/auth/web-login", tags=["Authentication"], summary="Sign in using a browser session")
    def web_login(data: LoginRequest, request: Request, response: Response):
        # Browser session tokens are opaque, revocable and never returned in JSON.
        user = authenticate_credentials(data)
        opaque = secrets.token_hex(32)
        now = int(time.time())
        with transaction(db_file) as db:
            db.execute("DELETE FROM web_sessions WHERE expires_at<=?", (now,))
            previous = request.cookies.get(SESSION_COOKIE)
            if previous:
                db.execute("DELETE FROM web_sessions WHERE token_hash=?",
                           (hashlib.sha256(previous.encode("utf-8")).hexdigest(),))
            db.execute("INSERT INTO web_sessions(token_hash,user_id,created_at,expires_at) VALUES(?,?,?,?)",
                       (hashlib.sha256(opaque.encode("ascii")).hexdigest(),user["id"],now,now+SESSION_TTL_SECONDS))
        response.set_cookie(SESSION_COOKIE, opaque, httponly=True,
                            secure=cookie_secure(request), samesite="lax", max_age=SESSION_TTL_SECONDS, path="/")
        response.headers["Cache-Control"] = "no-store"
        return {"status": "signed_in"}

    @app.post("/api/auth/logout", tags=["Authentication"], summary="Revoke web session")
    def logout(request: Request, response: Response):
        token = request.cookies.get(SESSION_COOKIE)
        if token:
            check_cookie_origin(request)
            with transaction(db_file) as db:
                db.execute("DELETE FROM web_sessions WHERE token_hash=?",
                           (hashlib.sha256(token.encode("utf-8")).hexdigest(),))
        response.delete_cookie(SESSION_COOKIE, path="/", secure=cookie_secure(request),
                               httponly=True, samesite="lax")
        response.headers["Cache-Control"] = "no-store"
        return {"status": "signed_out"}

    @app.get("/api/me", response_model=UserProfile, tags=["Account"], summary="View profile",
             responses={401: ERRORS[401]},
             openapi_extra={"responses": {"200": {"content": {"application/json": {
                 "example": ALICE_PROFILE_EXAMPLE}}}}})
    def me(response: Response, user: Annotated[sqlite3.Row, Depends(get_user)]):
        response.headers["Cache-Control"] = "private, no-store"
        return dict(user)

    @app.get("/api/games", response_model=list[Game], tags=["Games"],
             summary="List or search games", responses={400: ERRORS[400], 401: ERRORS[401]},
             description="Public catalog: purchased is based on the authenticated user's actual SQLite licenses across all platforms. Guests see purchased=false; invalid JWTs are rejected. Optional title search.",
             openapi_extra={"security": [{}],
                            "responses": {"200": {"content": {"application/json": {
                                "example": ALICE_CATALOG_EXAMPLE}}}}})
    def list_games(user: Annotated[sqlite3.Row | None, Depends(optional_user)],
                   q: Annotated[str | None, Query(min_length=1, max_length=80, description="Search by game title", examples=["Grand"])] = None):
        with closing(connect(db_file)) as db:
            if q is None:
                rows = db.execute("SELECT * FROM games WHERE active=1 ORDER BY id").fetchall()
            else:
                escaped = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                rows = db.execute("SELECT * FROM games WHERE active=1 AND title LIKE ? ESCAPE '\\' COLLATE NOCASE ORDER BY id",
                                  (f"%{escaped}%",)).fetchall()
            purchased_ids = set()
            if user is not None:
                purchased_ids = {r["game_id"] for r in db.execute(
                    "SELECT DISTINCT oi.game_id FROM active_order_items oi "
                    "JOIN orders o ON o.id=oi.order_id WHERE o.user_id=?",
                    (user["id"],)
                ).fetchall()}
        return [card(r, purchased=r["id"] in purchased_ids) for r in rows]

    @app.get("/api/games/{id}", response_model=GameDetail, tags=["Games"],
             summary="Game details", responses={400: ERRORS[400],404: ERRORS[404],401: ERRORS[401]},
             description="Public game details, including purchased=true for games with any issued license owned by the JWT user on any platform. Guests see false.",
             openapi_extra={"security": [{}],
                            "responses": {"200": {"content": {"application/json": {
                                "example": ALICE_GAME_DETAIL_EXAMPLE}}}}})
    def game_detail(id: Annotated[int, ApiPath(ge=1, examples=[1001])],
                    user: Annotated[sqlite3.Row | None, Depends(optional_user)]):
        with closing(connect(db_file)) as db:
            row = db.execute("SELECT * FROM games WHERE id=? AND active=1",(id,)).fetchone()
            if not row:
                fail(404, "GAME_NOT_FOUND", "Game not found")
            purchased = False
            if user is not None:
                purchased = db.execute(
                    "SELECT 1 FROM active_order_items oi JOIN orders o ON o.id=oi.order_id "
                    "WHERE o.user_id=? AND oi.game_id=? LIMIT 1",
                    (user["id"], id)
                ).fetchone() is not None
            offers = db.execute("""
                SELECT ofr.platform,ofr.price_cents,ofr.stock_total-COUNT(oi.id) AS available
                FROM game_offers ofr
                LEFT JOIN active_order_items oi ON oi.game_id=ofr.game_id
                                        AND oi.platform=ofr.platform
                WHERE ofr.game_id=?
                GROUP BY ofr.game_id,ofr.platform
                ORDER BY CASE WHEN ofr.platform='PS5' THEN 0
                              WHEN ofr.platform='Xbox Series X|S' THEN 1 ELSE 2 END
            """, (id,)).fetchall()
        metadata = GAME_DETAILS.get(id, {"genre": "PC game", "features": []})
        return {**card(row, purchased=purchased), "description": row["description"],
                "genre": metadata["genre"], "features": metadata["features"],
                "platform": row["platform"],
                "offers": [dict(platform=x["platform"], price=x["price_cents"]/100,
                                currency="USD", available=max(0,x["available"])) for x in offers]}

    @app.post("/api/orders", response_model=Order, status_code=201,
              tags=["Orders"], summary="Place demo order",
              description="Each order purchases exactly one game and issues one activation key. Send a single game_id in game_ids (PC) or one item with game_id, platform=PC and quantity=1. Previously purchased titles return 409 GAME_ALREADY_PURCHASED. Stock checks and checkout are atomic.",
              responses=ERRORS,
              openapi_extra={
                  "requestBody": {"content": {"application/json": {
                      "example": ALICE_NEW_ORDER_EXAMPLE}}},
                  "responses": {"409": {"content": {"application/json": {
                      "example": {"error": "GAME_ALREADY_PURCHASED",
                                  "message": "You already own this game."}}}}}
              })
    def create_order(data: CreateOrderRequest,
                     request: Request,
                     user: Annotated[sqlite3.Row, Depends(get_user)],
                     credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)]):
        user_id = user["id"]
        if data.game_ids is not None:
            lines = [(gid, "PC", 1) for gid in data.game_ids]
        else:
            lines = [(line.game_id, line.platform, line.quantity) for line in data.items]
        # BEGIN IMMEDIATE serializes the generation check with Reset Lab and purchases.
        with transaction(db_file) as db:
            epoch_row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
            current_epoch = int(epoch_row["generation"]) if epoch_row else 0
            if session_identity(request, credentials) != user_id or current_epoch != current_reset_generation(db_file):
                fail(401, "UNAUTHORIZED", "Sign in to continue")
            offers = {}
            for game_id, platform, quantity in lines:
                game = db.execute(
                    "SELECT id,title,active FROM games WHERE id=?", (game_id,)
                ).fetchone()
                if not game or not game["active"]:
                    fail(404, "GAME_NOT_FOUND", f"Game not found: {game_id}")
                owned = db.execute(
                    "SELECT 1 FROM active_order_items oi JOIN orders o ON o.id=oi.order_id "
                    "WHERE o.user_id=? AND oi.game_id=? LIMIT 1",
                    (user_id, game_id)
                ).fetchone()
                if owned:
                    fail(409, "GAME_ALREADY_PURCHASED", "You already own this game.")
                offer = db.execute(
                    "SELECT price_cents,stock_total FROM game_offers "
                    "WHERE game_id=? AND platform=?", (game_id, platform)
                ).fetchone()
                if not offer:
                    fail(404, "PLATFORM_NOT_AVAILABLE",
                         f"Game {game_id} is not offered for {platform}")
                issued = db.execute(
                    "SELECT COUNT(*) FROM active_order_items WHERE game_id=? AND platform=?",
                    (game_id, platform)
                ).fetchone()[0]
                if issued + quantity > offer["stock_total"]:
                    fail(409, "INSUFFICIENT_LICENSE_STOCK",
                         f"Only {max(0,offer['stock_total']-issued)} licenses left "
                         f"for game {game_id} on {platform}")
                offers[(game_id, platform)] = (game["title"], offer["price_cents"])
            total = sum(offers[(game_id, platform)][1] for game_id, platform, _ in lines)
            cursor = db.execute(
                "INSERT INTO orders (user_id,total_cents,created_at,refund_tracked) VALUES (?,?,?,1)",
                (user_id,total,datetime.now(timezone.utc).isoformat().replace("+00:00","Z"))
            )
            order_id = cursor.lastrowid
            for game_id, platform, _quantity in lines:
                title, price = offers[(game_id,platform)]
                try:
                    db.execute(
                        "INSERT INTO order_items "
                        "(order_id,game_id,platform,title,price_cents,license_key) "
                        "VALUES (?,?,?,?,?,?)",
                        (order_id,game_id,platform,title,price,make_license_key())
                    )
                except sqlite3.IntegrityError as exc:
                    if "GAME_ALREADY_PURCHASED" in str(exc):
                        fail(409, "GAME_ALREADY_PURCHASED", "You already own this game.")
                    raise
            result = read_order(db, order_id)
        return result

    @app.get("/api/orders", response_model=list[Order], tags=["Orders"],
             summary="Order history", responses={401: ERRORS[401]},
             description="Alice: order 5001; Bob: order 5003. Each initial order contains one game. Activation keys are not included. The example shows Alice's records on a fresh demo database.",
             openapi_extra={"responses": {"200": {"content": {"application/json": {
                 "example": ALICE_ORDERS_EXAMPLE}}}}})
    def orders(user: Annotated[sqlite3.Row, Depends(get_user)]):
        with closing(connect(db_file)) as db:
            rows = db.execute("SELECT id FROM orders WHERE user_id=? ORDER BY id DESC",(user["id"],)).fetchall()
            return [read_order(db,row["id"]) for row in rows]

    def session_for_write(db, request, credentials, user_id):
        row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
        if session_identity(request, credentials) != user_id or (
            row and int(row[0]) != current_reset_generation(db_file)
        ):
            fail(401, "UNAUTHORIZED", "Sign in to continue")

    @app.get("/api/orders/{order_id}/refund", response_model=RefundState, tags=["Orders"], responses=ERRORS)
    def preview_refund(order_id: Annotated[int, ApiPath(ge=1, le=2**31-1)],
                       user: Annotated[sqlite3.Row, Depends(get_user)]):
        with closing(connect(db_file)) as db:
            result = refund_status(db, user["id"], order_id, datetime.now(timezone.utc))
        if result is None:
            fail(404, "ORDER_NOT_FOUND", "Order not found.")
        return result

    @app.post("/api/orders/{order_id}/refund", response_model=RefundState, tags=["Orders"], responses=ERRORS)
    def confirm_refund(order_id: Annotated[int, ApiPath(ge=1, le=2**31-1)],
                       request: Request,
                       user: Annotated[sqlite3.Row, Depends(get_user)],
                       credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)]):
        with transaction(db_file) as db:
            session_for_write(db, request, credentials, user["id"])
            result = refund_order(db, user["id"], order_id)
            if result is None:
                fail(404, "ORDER_NOT_FOUND", "Order not found.")
            if result["status"] == "NOT_ELIGIBLE":
                fail(409, "REFUND_NOT_ELIGIBLE", result["reason"])
            return result

    @app.post("/api/orders/{order_id}/licenses/{game_id}", response_model=list[IssuedLicense],
              tags=["Orders"], summary="Confirm disclosure of a purchased key", responses=ERRORS)
    @app.get("/api/orders/{order_id}/licenses/{game_id}", response_model=list[IssuedLicense],
             tags=["Orders"], summary="Read an already disclosed key", responses=ERRORS)
    def order_licenses(order_id: Annotated[int, ApiPath(ge=1, le=2**31-1)],
                       game_id: Annotated[int, ApiPath(ge=1, le=2**31-1)], response: Response,
                       request: Request, user: Annotated[sqlite3.Row, Depends(get_user)],
                       credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)]):
        with transaction(db_file) as db:
            session_for_write(db, request, credentials, user["id"])
            rows = db.execute("""SELECT oi.id,oi.platform,oi.license_key,oi.first_revealed_at,o.refund_tracked
                FROM active_order_items oi JOIN orders o ON o.id=oi.order_id
                WHERE o.user_id=? AND o.id=? AND oi.game_id=? ORDER BY oi.id""",
                (user["id"], order_id, game_id)).fetchall()
            if not rows:
                fail(404, "LICENSE_NOT_FOUND", "No license found for this purchase.")
            if request.method == "GET" and any(r["refund_tracked"] and not r["first_revealed_at"] for r in rows):
                fail(409, "KEY_NOT_REVEALED", "Confirm first disclosure before showing this key.")
            stamp = datetime.now(timezone.utc).isoformat()
            db.executemany("UPDATE order_items SET first_revealed_at=? WHERE id=? AND first_revealed_at IS NULL",
                           [(stamp, r["id"]) for r in rows])
            result = [{"platform": r["platform"], "license_key": r["license_key"],
                       "first_revealed_at": r["first_revealed_at"] or stamp} for r in rows]
        response.headers["Cache-Control"] = "private, no-store"
        return result

    def list_library(user_id: int, *, include_keys: bool):
        columns = ",oi.license_key" if include_keys else ""
        access = " AND (o.refund_tracked=0 OR oi.first_revealed_at IS NOT NULL)" if include_keys else ""
        with closing(connect(db_file)) as db:
            rows = db.execute(f"""SELECT oi.game_id,oi.title,oi.platform,g.image,oi.first_revealed_at,
                o.id AS order_id,o.created_at AS purchased_at{columns} FROM active_order_items oi
                JOIN orders o ON o.id=oi.order_id JOIN games g ON g.id=oi.game_id
                WHERE o.user_id=?{access} ORDER BY o.id DESC,oi.id""", (user_id,)).fetchall()
        return [dict(row) for row in rows]

    @app.get("/api/library/summary", response_model=list[LibrarySummary], tags=["Library"],
             summary="Owned games without activation keys", responses={401: ERRORS[401]})
    def library_summary(user: Annotated[sqlite3.Row, Depends(get_user)]):
        return list_library(user["id"], include_keys=False)

    @app.get("/api/library", response_model=list[LibraryItem], tags=["Library"],
             summary="Owned games and activation keys", responses={401: ERRORS[401]},
             description="Returns keys from legacy orders and keys already disclosed. New unrevealed keys are excluded. Use the library summary to list all owned games.",
             openapi_extra={"responses": {"200": {"content": {"application/json": {
                 "example": ALICE_LIBRARY_EXAMPLE}}}}})
    def library(response: Response, user: Annotated[sqlite3.Row, Depends(get_user)]):
        response.headers["Cache-Control"] = "private, no-store"
        return list_library(user["id"], include_keys=True)

    # External modules may reuse the validated session dependency without importing store internals.
    if extra_router_factory is not None:
        def get_session_identity(request: Request,
                                 credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(BEARER)]):
            user_id = session_identity(request, credentials)
            return (user_id, current_reset_generation(db_file))

        app.include_router(extra_router_factory(get_session_identity))

    # Document the actual validation status (400).
    default_openapi = app.openapi

    def actual_openapi():
        schema = default_openapi()
        for path, methods in schema.get("paths", {}).items():
            for operation in methods.values():
                if isinstance(operation, dict):
                    operation.get("responses", {}).pop("422", None)
        return schema

    app.openapi = actual_openapi
    return app


app = create_app()
