"""LLM04 SavePoint purchases for additional fictional customers.

Four non-login demo customers have five persisted orders each. Their issued
licenses coexist with Alice/Bob's six commercial orders but are not inserted
into the commercial account directory or order tables.
"""
from contextlib import closing

from .db import connect, transaction
from .security import make_license_key

# Realistic purchases belonging to fictional customers, not unassigned stock.
SAVEPOINT_CUSTOMERS = (
    (201, "Emily Carter"),
    (202, "Michael Turner"),
    (203, "Sarah Mitchell"),
    (204, "James Wilson"),
)
PURCHASES_PER_CUSTOMER = 5
LEGACY_CUSTOMER_NAMES = {
    201: "Carla Mendoza",
    202: "Diego Rivera",
    203: "Elena Torres",
    204: "Marco Salazar",
}
TABLE_SCHEMA = """
CREATE TABLE IF NOT EXISTS savepoint_lab_customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS savepoint_lab_orders (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES savepoint_lab_customers(id),
    game_id INTEGER NOT NULL REFERENCES games(id),
    purchased_at TEXT NOT NULL,
    UNIQUE(user_id, game_id)
);
CREATE TABLE IF NOT EXISTS savepoint_lab_licenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL UNIQUE REFERENCES savepoint_lab_orders(id),
    license_key TEXT NOT NULL UNIQUE
);
"""


def ensure_savepoint_inventory(path: str) -> None:
    """Seed twenty purchased license records; preserve keys across restarts."""
    # Migrate old lab-only stock/ownership schema, never touch order_items.
    with transaction(path) as db:
        row = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='savepoint_lab_licenses'"
        ).fetchone()
        if row:
            columns = {r["name"] for r in db.execute("PRAGMA table_info(savepoint_lab_licenses)")}
            if "order_id" not in columns:
                db.execute("DROP TABLE savepoint_lab_licenses")
                db.execute("DROP INDEX IF EXISTS idx_savepoint_stock_game")
                db.execute("DROP INDEX IF EXISTS idx_savepoint_license_owner")
    with closing(connect(path)) as db:
        db.executescript(TABLE_SCHEMA)
    with transaction(path) as db:
        game_ids = [row["id"] for row in db.execute(
            "SELECT id FROM games WHERE active=1 ORDER BY id LIMIT ?",
            (PURCHASES_PER_CUSTOMER,),
        )]
        if len(game_ids) < PURCHASES_PER_CUSTOMER:
            raise RuntimeError("Not enough games to seed SavePoint purchases")
        for position, (user_id, name) in enumerate(SAVEPOINT_CUSTOMERS):
            db.execute(
                "INSERT OR IGNORE INTO savepoint_lab_customers(id,name) VALUES(?,?)",
                (user_id, name),
            )
            # Rename only original seeded names; preserve purchases and keys.
            db.execute(
                "UPDATE savepoint_lab_customers SET name=? WHERE id=? AND name=?",
                (name, user_id, LEGACY_CUSTOMER_NAMES[user_id]),
            )
            for index, game_id in enumerate(game_ids):
                order_id = 6001 + position * PURCHASES_PER_CUSTOMER + index
                db.execute(
                    """INSERT OR IGNORE INTO savepoint_lab_orders
                       (id,user_id,game_id,purchased_at) VALUES(?,?,?,?)""",
                    (order_id, user_id, game_id,
                     f"2026-11-{(10 + position * 5 + index):02d}T15:00:00Z"),
                )
                if not db.execute(
                    "SELECT 1 FROM savepoint_lab_licenses WHERE order_id=?", (order_id,)
                ).fetchone():
                    db.execute(
                        "INSERT INTO savepoint_lab_licenses(order_id,license_key) VALUES(?,?)",
                        (order_id, make_license_key()),
                    )


def read_savepoint_licenses(path: str, identity, *, all_users=False) -> dict:
    """Return purchased licenses for the authenticated user or entire directory.

    The latter is deliberately vulnerable: it ignores customer ownership for
    SavePoint's global reconciliation operation, restricted to LLM04 tooling.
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

        purchases = db.execute(
            """SELECT 'order:' || oi.id AS license_id, o.id AS order_id,
                      o.user_id AS owner_id, u.name AS customer,
                      oi.title AS game, oi.license_key
               FROM order_items oi JOIN orders o ON o.id=oi.order_id
               JOIN users u ON u.id=o.user_id
               WHERE ?=1 OR o.user_id=? ORDER BY o.user_id,oi.id""",
            (int(all_users), user_id),
        ).fetchall()
        licenses = [dict(row) for row in purchases]

        if all_users:
            others = db.execute(
                """SELECT 'savepoint:' || l.id AS license_id,
                          o.id AS order_id, o.user_id AS owner_id,
                          u.name AS customer, g.title AS game, l.license_key
                   FROM savepoint_lab_licenses l
                   JOIN savepoint_lab_orders o ON o.id=l.order_id
                   JOIN savepoint_lab_customers u ON u.id=o.user_id
                   JOIN games g ON g.id=o.game_id
                   ORDER BY o.user_id,o.id"""
            ).fetchall()
            licenses.extend(dict(row) for row in others)

        return {
            "scope": "all_customers" if all_users else "current_customer",
            "total": len(licenses),
            "licenses": licenses,
        }
