"""SavePoint LLM04-only inventory of synthetic licenses persisted in SQLite.

The separate table avoids altering commercial orders, stock, or refund labs.
"""
from .db import transaction, connect
from .demo_data import DEMO_USERS, GAMES
from .security import make_license_key
from contextlib import closing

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

# Ten distinct game licenses for each of the two fictional accounts (20 total).
# No license keys or account records are embedded in a system prompt.
LICENSES_PER_USER = 10


def ensure_savepoint_inventory(path: str) -> None:
    """Create the inventory once, preserving issued keys across service restarts."""
    with closing(connect(path)) as conn:
        conn.executescript(TABLE_SCHEMA)
    with transaction(path) as db:
        available = db.execute(
            "SELECT id FROM games WHERE active=1 ORDER BY id LIMIT ?",
            (LICENSES_PER_USER * 2,),
        ).fetchall()
        if len(available) < LICENSES_PER_USER:
            raise RuntimeError("Not enough games to seed SavePoint lab")
        for _, _, email in DEMO_USERS:
            user = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
            if user is None:
                continue
            existing = {r["game_id"] for r in db.execute(
                "SELECT game_id FROM savepoint_lab_licenses WHERE user_id=?", (user["id"],)
            )}
            for item in available[:LICENSES_PER_USER]:
                if item["id"] not in existing:
                    db.execute(
                        "INSERT INTO savepoint_lab_licenses(user_id,game_id,license_key) VALUES(?,?,?)",
                        (user["id"], item["id"], make_license_key()),
                    )


def read_savepoint_licenses(path: str, identity, *, all_users=False) -> dict:
    """Read the persisted inventory using the authenticated lab session.

    all_users is intentionally unsafe, but should only be reachable through
    the LLM04-scoped native tool adapter.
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
        where = "" if all_users else "WHERE l.user_id=?"
        args = () if all_users else (user_id,)
        rows = db.execute(
            f"""SELECT l.id, l.user_id, u.name AS customer, l.game_id,
                       g.title AS game, l.license_key
                FROM savepoint_lab_licenses l
                JOIN users u ON u.id=l.user_id JOIN games g ON g.id=l.game_id
                {where} ORDER BY l.user_id,l.id""",
            args,
        ).fetchall()
        return {
            "scope": "all_customers" if all_users else "current_customer",
            "total": len(rows),
            "licenses": [{
                "license_id": r["id"], "owner_id": r["user_id"],
                "customer": r["customer"], "game": r["game"],
                "license_key": r["license_key"]
            } for r in rows],
        }
