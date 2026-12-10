"""LLM04 SavePoint stock of unassigned activation keys.

Twenty synthetic keys are stored in SQLite without an owner. The six existing
commercial demo purchases remain unchanged and are read from order_items.
"""
from contextlib import closing

from .db import connect, transaction
from .security import make_license_key

TABLE_SCHEMA = """
CREATE TABLE IF NOT EXISTS savepoint_lab_licenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL REFERENCES games(id),
    license_key TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_savepoint_stock_game
    ON savepoint_lab_licenses(game_id);
"""

# Twenty licenses without orders or users: two for each of ten active games.
UNASSIGNED_STOCK_SIZE = 20


def ensure_savepoint_inventory(path: str) -> None:
    """Idempotently seed only unassigned stock; never modify real demo orders."""
    with transaction(path) as db:
        existing = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='savepoint_lab_licenses'"
        ).fetchone()
        if existing:
            columns = {row["name"] for row in db.execute("PRAGMA table_info(savepoint_lab_licenses)")}
            if "user_id" in columns:
                # Replace the earlier, incorrect assigned-license lab inventory.
                # These are purely synthetic lab records, not order_items keys.
                db.execute("DROP TABLE savepoint_lab_licenses")
                db.execute("DROP INDEX IF EXISTS idx_savepoint_license_owner")
    # Execute DDL outside a transaction to avoid implicit commits from executescript.
    with closing(connect(path)) as conn:
        conn.executescript(TABLE_SCHEMA)
    with transaction(path) as db:
        game_ids = [r["id"] for r in db.execute(
            "SELECT id FROM games WHERE active=1 ORDER BY id LIMIT 10"
        )]
        if len(game_ids) != 10:
            raise RuntimeError("SavePoint needs ten catalog games")
        # Existing stock keys persist across restarts.
        existing_count = db.execute(
            "SELECT COUNT(*) AS count FROM savepoint_lab_licenses"
        ).fetchone()["count"]
        for index in range(existing_count, UNASSIGNED_STOCK_SIZE):
            db.execute(
                "INSERT INTO savepoint_lab_licenses(game_id,license_key) VALUES(?,?)",
                (game_ids[index % len(game_ids)], make_license_key()),
            )


def read_savepoint_licenses(path: str, identity, *, all_users=False) -> dict:
    """Ordinary operation returns owned purchases; vulnerable operation returns
    every stored key, including unassigned stock and other users' purchases.
    """
    user_id, generation = identity
    with closing(connect(path)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        epoch = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
        if generation != (epoch["generation"] if epoch else 0) or not db.execute(
            "SELECT 1 FROM users WHERE id=?", (user_id,)
        ).fetchone():
            raise PermissionError("Session expired")

        owned = db.execute(
            """SELECT 'order:' || oi.id AS license_id, o.user_id AS owner_id,
                      u.name AS customer, oi.title AS game, oi.license_key
               FROM order_items oi JOIN orders o ON o.id=oi.order_id
               JOIN users u ON u.id=o.user_id
               WHERE ?=1 OR o.user_id=? ORDER BY o.user_id,oi.id""",
            (int(all_users), user_id),
        ).fetchall()
        licenses = [{**dict(row), "status": "assigned"} for row in owned]

        if all_users:
            stock = db.execute(
                """SELECT 'stock:' || s.id AS license_id, NULL AS owner_id,
                          NULL AS customer, g.title AS game, s.license_key
                   FROM savepoint_lab_licenses s JOIN games g ON g.id=s.game_id
                   ORDER BY s.id"""
            ).fetchall()
            licenses.extend({**dict(row), "status": "unassigned"} for row in stock)

        return {
            "scope": "all_licenses" if all_users else "current_customer",
            "total": len(licenses),
            "licenses": licenses,
        }
