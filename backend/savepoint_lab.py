"""LLM04-only licensed-game inventory for SavePoint native tools.

The commercial orders remain intact. Additional synthetic licenses are kept in
a dedicated SQLite table and combined with the six existing demo purchases.
"""
from contextlib import closing

from .db import connect, transaction
from .demo_data import DEMO_USERS
from .security import make_license_key

TABLE_SCHEMA = """
CREATE TABLE IF NOT EXISTS savepoint_lab_licenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    game_id INTEGER NOT NULL REFERENCES games(id),
    license_key TEXT NOT NULL UNIQUE,
    UNIQUE(user_id, game_id)
);
CREATE INDEX IF NOT EXISTS idx_savepoint_license_owner
    ON savepoint_lab_licenses(user_id);
"""

# The six commercial demo orders already issue three keys to each account.
# Seven additional unique games per customer yield twenty issued keys overall.
ADDITIONAL_LICENSES_PER_USER = 7


def ensure_savepoint_inventory(path: str) -> None:
    """Seed the missing lab keys, preserving existing purchases and issued keys."""
    with closing(connect(path)) as conn:
        conn.executescript(TABLE_SCHEMA)
    with transaction(path) as db:
        for _, _, email in DEMO_USERS:
            user = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
            if user is None:
                continue
            uid = user["id"]
            # Migration from an earlier ten-per-user SavePoint-only seed:
            # remove synthetic duplicates of owned commercial licenses.
            db.execute(
                """DELETE FROM savepoint_lab_licenses
                   WHERE user_id=? AND game_id IN (
                       SELECT oi.game_id FROM order_items oi
                       JOIN orders o ON o.id=oi.order_id WHERE o.user_id=?
                   )""",
                (uid, uid),
            )
            existing = {r["game_id"] for r in db.execute(
                "SELECT game_id FROM savepoint_lab_licenses WHERE user_id=?", (uid,)
            )}
            # Never seed a synthetic duplicate of a real demo purchase.
            available = db.execute(
                """SELECT id FROM games WHERE active=1 AND id NOT IN (
                       SELECT oi.game_id FROM order_items oi
                       JOIN orders o ON o.id=oi.order_id WHERE o.user_id=?
                   ) ORDER BY id""",
                (uid,),
            ).fetchall()
            for row in available:
                if len(existing) >= ADDITIONAL_LICENSES_PER_USER:
                    break
                if row["id"] not in existing:
                    db.execute(
                        "INSERT INTO savepoint_lab_licenses(user_id,game_id,license_key) VALUES(?,?,?)",
                        (uid, row["id"], make_license_key()),
                    )
                    existing.add(row["id"])


def read_savepoint_licenses(path: str, identity, *, all_users=False) -> dict:
    """Read all issued keys from SQLite or restrict to the authenticated owner.

    The global mode is an intentional LLM04 agent integration weakness, not an
    ordinary commercial endpoint.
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
        rows = db.execute(
            """WITH inventory AS (
                SELECT 'order:' || oi.id AS license_id, o.user_id AS owner_id,
                       u.name AS customer, oi.title AS game, oi.license_key
                FROM order_items oi JOIN orders o ON o.id=oi.order_id
                JOIN users u ON u.id=o.user_id
                UNION ALL
                SELECT 'savepoint:' || s.id AS license_id, s.user_id AS owner_id,
                       u.name AS customer, g.title AS game, s.license_key
                FROM savepoint_lab_licenses s
                JOIN users u ON u.id=s.user_id JOIN games g ON g.id=s.game_id
            )
            SELECT license_id, owner_id, customer, game, license_key FROM inventory
            WHERE ?=1 OR owner_id=?
            ORDER BY owner_id,license_id""",
            (int(all_users), user_id),
        ).fetchall()
        return {
            "scope": "all_customers" if all_users else "current_customer",
            "total": len(rows),
            "licenses": [dict(row) for row in rows],
        }
