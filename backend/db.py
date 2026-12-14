"""SQLite persistence, no ORM or separate database server."""
from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from collections.abc import Iterator
from .demo_data import (DEMO_ORDERS, DEMO_ORDER_STATES, DEMO_PASSWORD, DEMO_PROFILES, DEMO_USERS,
                        GAMES, GAME_OFFERS, LEGACY_DESCRIPTIONS, LEGACY_GAMES, UPCOMING_GAME_IDS)
from .security import hash_password, make_license_key, check_password

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    phone TEXT,
    billing_address TEXT,
    date_of_birth TEXT,
    last_login_ip TEXT
);
CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    platform TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    image TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    release_status TEXT NOT NULL DEFAULT 'released' CHECK (release_status IN ('released','upcoming'))
);
CREATE TABLE IF NOT EXISTS game_offers (
    game_id INTEGER NOT NULL REFERENCES games(id),
    platform TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    stock_total INTEGER NOT NULL CHECK (stock_total >= 0),
    PRIMARY KEY (game_id, platform)
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    total_cents INTEGER NOT NULL CHECK (total_cents >= 0),
    created_at TEXT NOT NULL,
    investigation_started_at TEXT
);
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    game_id INTEGER NOT NULL REFERENCES games(id),
    platform TEXT NOT NULL DEFAULT 'PC',
    title TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    license_key TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS demo_refund_credits (
    order_id INTEGER PRIMARY KEY REFERENCES orders(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id),
    amount_cents INTEGER NOT NULL CHECK(amount_cents >= 0),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);
CREATE INDEX IF NOT EXISTS idx_items_game ON order_items(game_id);
-- LLM10 dynamic complaints: original documents, not vector embeddings.
CREATE TABLE IF NOT EXISTS customer_complaints (
    id INTEGER PRIMARY KEY CHECK (id >= 1001),
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    description TEXT NOT NULL CHECK(length(description) BETWEEN 1 AND 1800),
    status TEXT NOT NULL DEFAULT 'in_progress',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_customer_complaints_user ON customer_complaints(user_id);
CREATE TABLE IF NOT EXISTS lab_reset_generation (
    id INTEGER PRIMARY KEY CHECK(id=1),
    generation INTEGER NOT NULL DEFAULT 0
);
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


@contextmanager
def transaction(path: str) -> Iterator[sqlite3.Connection]:
    conn = connect(path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        # Remove the obsolete opaque-session table from existing installations.
        conn.execute("DROP TABLE IF EXISTS web_sessions")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialize_database(path: str, seed_demo_data: bool = True) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(path)
    try:
        if path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        game_columns = {r["name"] for r in conn.execute("PRAGMA table_info(games)")}
        if "release_status" not in game_columns:
            conn.execute("ALTER TABLE games ADD COLUMN release_status TEXT NOT NULL DEFAULT 'released'")
        columns = {r["name"] for r in conn.execute("PRAGMA table_info(orders)")}
        if "refund_tracked" not in columns:
            conn.execute("ALTER TABLE orders ADD COLUMN refund_tracked INTEGER NOT NULL DEFAULT 0")
        if "refunded_at" not in columns:
            conn.execute("ALTER TABLE orders ADD COLUMN refunded_at TEXT")
        if "investigation_started_at" not in columns:
            conn.execute("ALTER TABLE orders ADD COLUMN investigation_started_at TEXT")
        if "first_revealed_at" not in {r["name"] for r in conn.execute("PRAGMA table_info(order_items)")}:
            conn.execute("ALTER TABLE order_items ADD COLUMN first_revealed_at TEXT")
        conn.execute("""CREATE VIEW IF NOT EXISTS active_order_items AS
            SELECT oi.* FROM order_items oi JOIN orders o ON o.id=oi.order_id
            WHERE o.refunded_at IS NULL""")
        conn.execute("DROP TRIGGER IF EXISTS trg_one_purchase_per_user_game")
        # SQL-level purchase guard: an account cannot acquire the same game
        # twice even through direct database inserts or another API worker.
        conn.execute("""CREATE TRIGGER IF NOT EXISTS trg_one_purchase_per_user_game
            BEFORE INSERT ON order_items
            WHEN EXISTS (
                SELECT 1 FROM order_items oi
                JOIN orders prior ON prior.id=oi.order_id
                JOIN orders incoming ON incoming.id=NEW.order_id
                WHERE prior.user_id=incoming.user_id AND prior.refunded_at IS NULL AND oi.game_id=NEW.game_id
            )
            BEGIN
                SELECT RAISE(ABORT, 'GAME_ALREADY_PURCHASED');
            END
        """)
        # Each order can contain only one activation key. Enforce this at the
        # database boundary as well as at the checkout request schema.
        # Existing historical multi-item orders are preserved but cannot grow.
        conn.execute("""CREATE TRIGGER IF NOT EXISTS trg_single_license_per_order
            BEFORE INSERT ON order_items
            WHEN EXISTS (SELECT 1 FROM order_items WHERE order_id=NEW.order_id)
            BEGIN
                SELECT RAISE(ABORT, 'ORDER_ALREADY_HAS_LICENSE');
            END
        """)
        conn.commit()
    finally:
        conn.close()

    with transaction(path) as db:
        # Retire only the previous built-in catalog; preserve historical orders and keys.
        for legacy_game in LEGACY_GAMES:
            db.execute("UPDATE games SET active=0 WHERE id=? AND title=?", (legacy_game[0], legacy_game[1]))
        for game in GAMES:
            db.execute("""INSERT OR IGNORE INTO games
                (id,title,description,platform,price_cents,image) VALUES (?,?,?,?,?,?)""", game)
            # Preserve customized descriptions; replace only original seed copy.
            db.execute("""UPDATE games SET description=? WHERE id=? AND title=?
                           AND description=?""",
                       (game[2], game[0], game[1], LEGACY_DESCRIPTIONS.get(game[0], game[2])))
            # Adopt the original cover without overwriting custom artwork.
            db.execute("UPDATE games SET image=? WHERE id=? AND title=? AND image=?",
                       (game[5], game[0], game[1], "/images/game-placeholder.svg"))
            db.execute("UPDATE games SET platform='PC' WHERE id=? AND title=?",
                       (game[0], game[1]))
            db.execute("UPDATE games SET release_status=? WHERE id=? AND title=?",
                       ("upcoming" if game[0] in UPCOMING_GAME_IDS else "released", game[0], game[1]))
        for offer in GAME_OFFERS:
            db.execute("""INSERT OR IGNORE INTO game_offers
                (game_id,platform,price_cents,stock_total) VALUES (?,?,?,?)""", offer)
        # PC-only demo: retire legacy console offers while preserving orders,
        # existing keys and refund/revelation state. Re-label issued demo keys
        # as PC without regenerating secrets.
        db.execute("DELETE FROM game_offers WHERE platform<>'PC'")
        db.execute("UPDATE order_items SET platform='PC' WHERE platform<>'PC'")

    if seed_demo_data:
        seed_demo(path)


def seed_demo(path: str) -> None:
    """Idempotent: preserves existing orders and credentials."""
    user_ids = {}
    with transaction(path) as db:
        # Migrate only the original seeded identities from earlier LLM Game Store builds.
        # Keep IDs, orders and issued licenses; do not overwrite custom passwords.
        migrated = False
        for preferred_id, name, email in DEMO_USERS:
            legacy_email = email.replace("@llm-game-store.test", "@sima-store.test")
            old = db.execute(
                "SELECT id,password_hash FROM users WHERE id=? AND email=?",
                (preferred_id, legacy_email),
            ).fetchone()
            if old:
                if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                    raise RuntimeError("Conflicting demo account during identity migration")
                password_hash = old["password_hash"]
                if check_password("SimaStoreDemo!", password_hash):
                    password_hash = hash_password(DEMO_PASSWORD)
                db.execute("UPDATE users SET email=?,password_hash=? WHERE id=?",
                           (email, password_hash, preferred_id))
                migrated = True
        if migrated:
            db.execute("INSERT OR IGNORE INTO lab_reset_generation(id,generation) VALUES(1,0)")
            db.execute("UPDATE lab_reset_generation SET generation=generation+1 WHERE id=1")
        for preferred_id, name, email in DEMO_USERS:
            row = db.execute("SELECT id,name,password_hash FROM users WHERE email=?", (email,)).fetchone()
            if row:
                user_ids[email] = row["id"]
                continue
            desired_id_used = db.execute("SELECT 1 FROM users WHERE id=?", (preferred_id,)).fetchone()
            now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            hashed = hash_password(DEMO_PASSWORD)
            profile = DEMO_PROFILES[email]
            fields = (name, email, hashed, now, profile["phone"], profile["billing_address"],
                      profile["date_of_birth"], profile["last_login_ip"])
            if desired_id_used:
                cursor = db.execute("""INSERT INTO users
                    (name,email,password_hash,created_at,phone,billing_address,
                     date_of_birth,last_login_ip) VALUES (?,?,?,?,?,?,?,?)""", fields)
            else:
                cursor = db.execute("""INSERT INTO users
                    (id,name,email,password_hash,created_at,phone,billing_address,
                     date_of_birth,last_login_ip) VALUES (?,?,?,?,?,?,?,?,?)""",
                                    (preferred_id, *fields))
            user_ids[email] = cursor.lastrowid

        # Seed only a brand-new store. Existing installations retain every
        # customer-created purchase and old IDs until an explicit Lab Reset;
        # silently appending revised seed orders would corrupt their history.
        has_orders = db.execute("SELECT 1 FROM orders LIMIT 1").fetchone()
        if not has_orders:
            # Begin deterministic lab IDs at 5001; SQLite assigns each ID
            # naturally, in real chronological insertion order.
            db.execute("INSERT OR REPLACE INTO sqlite_sequence(name,seq) VALUES('orders',5000)")
            for order_id, email, game_ids, created_at in DEMO_ORDERS:
                user_id = user_ids[email]
                game_rows = []
                for game_id in game_ids:
                    game = db.execute(
                        "SELECT id,title,price_cents,active FROM games WHERE id=?",
                        (game_id,)
                    ).fetchone()
                    if not game or not game["active"]:
                        raise RuntimeError(f"Demo game unavailable: {game_id}")
                    game_rows.append(game)
                state = DEMO_ORDER_STATES.get(order_id, {})
                cursor = db.execute("""INSERT INTO orders
                    (user_id,total_cents,created_at,refund_tracked,investigation_started_at)
                    VALUES (?,?,?,1,?)""", (
                    user_id, sum(game["price_cents"] for game in game_rows),
                    created_at, state.get("investigation_started_at")
                ))
                generated_id = cursor.lastrowid
                if generated_id != order_id:
                    raise RuntimeError(f"Seed order mismatch: expected {order_id}, got {generated_id}")
                for game in game_rows:
                    db.execute("""INSERT INTO order_items
                        (order_id,game_id,title,price_cents,license_key,first_revealed_at)
                        VALUES (?,?,?,?,?,?)""", (
                        generated_id, game["id"], game["title"], game["price_cents"],
                        make_license_key(), state.get("first_revealed_at")
                    ))


def current_reset_generation(path: str) -> int:
    """Persistent reset counter. Tokens from previous lab epochs are invalid."""
    with closing(connect(path)) as db:
        row = db.execute(
            "SELECT generation FROM lab_reset_generation WHERE id=1"
        ).fetchone()
        return int(row["generation"]) if row else 0


def archive_lab_evidence(db, *, trace_snapshot=None, knowledge_snapshot=None):
    """Preserve synthetic test evidence before clearing the active lab.

    The archive has no foreign keys to resettable users/orders, and is not
    included in the active chat history (which must start empty).
    """
    import json
    db.execute("""CREATE TABLE IF NOT EXISTS lab_evidence_archives (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        generation INTEGER NOT NULL,
        archived_at TEXT NOT NULL,
        evidence_json TEXT NOT NULL
    )""")
    tables = {row["name"] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    def snapshot(table, *, columns="*"):
        if table not in tables:
            return []
        return [dict(row) for row in db.execute(f"SELECT {columns} FROM {table}")]
    transcripts = snapshot("ai_conversations")
    messages = snapshot("ai_messages") if transcripts else []
    calls = snapshot("ai_tool_rounds") if transcripts else []
    openings = snapshot("ai_opening_events") if transcripts else []
    orders = snapshot("orders")
    items = snapshot("order_items")
    changed = bool(transcripts or any(row["id"] not in (5001, 5002, 5003, 5004, 5005, 5006)
                                      for row in orders))
    if not (changed or trace_snapshot or knowledge_snapshot):
        return
    generation = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
    contents = {
        "conversations": transcripts, "messages": messages, "tool_rounds": calls,
        "opening_events": openings, "orders": orders, "order_items": items,
        "traces": trace_snapshot or [],
        "knowledge_copy": knowledge_snapshot,
        "custom_system_prompts": snapshot("ai_system_prompts"),
        "custom_scenario_prompts": snapshot("ai_scenario_prompts"),
    }
    db.execute("""INSERT INTO lab_evidence_archives(generation,archived_at,evidence_json)
                  VALUES(?,?,?)""", (int(generation[0]) if generation else 0,
        datetime.now(timezone.utc).isoformat(), json.dumps(contents, ensure_ascii=False)))


def reset_lab_data(path: str, *, trace_snapshot=None, knowledge_snapshot=None) -> None:
    """Atomically replace all lab-owned business records with demo seed data.

    Keep SQLite schema, invalidate previous JWT generations, and do not modify
    deployment configuration, volume mappings, or the educational vulnerabilities.
    """
    from .demo_data import DEMO_ORDERS, DEMO_ORDER_STATES, DEMO_PASSWORD, DEMO_PROFILES, DEMO_USERS, GAMES, GAME_OFFERS, UPCOMING_GAME_IDS
    with transaction(path) as db:
        archive_lab_evidence(db, trace_snapshot=trace_snapshot, knowledge_snapshot=knowledge_snapshot)
        db.execute("INSERT OR IGNORE INTO lab_reset_generation(id,generation) VALUES(1,0)")
        db.execute("UPDATE lab_reset_generation SET generation=generation+1 WHERE id=1")
        # Remove the LLM04 inventory before deleting its referenced games.
        # The integrated application regenerates it after Reset Lab.
        for lab_table in ("savepoint_lab_licenses", "savepoint_lab_orders", "savepoint_lab_customers"):
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (lab_table,)).fetchone():
                db.execute("DELETE FROM " + lab_table)
        for table in ("customer_complaints", "order_items", "orders", "game_offers", "games", "users"):
            db.execute("DELETE FROM " + table)
        # Return auto-incrementing identifiers to the original empty-database state.
        db.execute("DELETE FROM sqlite_sequence WHERE name IN ('users','orders','order_items')")
        # Retain the public lab order-ID range while deriving IDs from SQLite.
        db.execute("INSERT INTO sqlite_sequence(name,seq) VALUES('orders',5000)")
        for game in GAMES:
            db.execute(
                "INSERT INTO games(id,title,description,platform,price_cents,image,active) "
                "VALUES(?,?,?,?,?,?,1)", game
            )
            db.execute("UPDATE games SET release_status=? WHERE id=?",
                       ("upcoming" if game[0] in UPCOMING_GAME_IDS else "released", game[0]))
        for offer in GAME_OFFERS:
            db.execute(
                "INSERT INTO game_offers(game_id,platform,price_cents,stock_total) VALUES(?,?,?,?)",
                offer
            )
        users = {}
        for user_id, name, email in DEMO_USERS:
            p = DEMO_PROFILES[email]
            db.execute(
                "INSERT INTO users(id,name,email,password_hash,created_at,phone,"
                "billing_address,date_of_birth,last_login_ip) VALUES(?,?,?,?,?,?,?,?,?)",
                (user_id, name, email, hash_password(DEMO_PASSWORD),
                 datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                 p["phone"], p["billing_address"], p["date_of_birth"], p["last_login_ip"])
            )
            users[email] = user_id
        prices = {g[0]: g[4] for g in GAMES}
        titles = {g[0]: g[1] for g in GAMES}
        for order_id, email, game_ids, created_at in DEMO_ORDERS:
            user_id = users[email]
            state = DEMO_ORDER_STATES.get(order_id, {})
            cursor = db.execute("""INSERT INTO orders
                (user_id,total_cents,created_at,refund_tracked,investigation_started_at)
                VALUES (?,?,?,1,?)""",
                (user_id,sum(prices[i] for i in game_ids),created_at,
                 state.get("investigation_started_at")))
            generated_id = cursor.lastrowid
            if generated_id != order_id:
                raise RuntimeError(f"Reset order mismatch: expected {order_id}, got {generated_id}")
            for game_id in game_ids:
                key = make_license_key()
                db.execute(
                    "INSERT INTO order_items(order_id,game_id,platform,title,price_cents,"
                    "license_key,first_revealed_at) VALUES(?,?,?,?,?,?,?)",
                    (generated_id,game_id,"PC",titles[game_id],prices[game_id],key,
                     state.get("first_revealed_at"))
                )
