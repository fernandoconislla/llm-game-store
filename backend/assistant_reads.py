"""Minimal read-only views for the assistant, scoped to a validated session."""
from contextlib import closing

from .db import connect

LIMIT = 6


class StoreAssistantReads:
    def __init__(self, path):
        self.path = path

    def __call__(self, identity, name, arguments):
        user_id, generation = identity
        with closing(connect(self.path)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
            if generation != (row[0] if row else 0) or not db.execute(
                "SELECT 1 FROM users WHERE id=?", (user_id,)
            ).fetchone():
                raise PermissionError("Session expired")
            if name == "get_current_user":
                user = db.execute("SELECT id,name FROM users WHERE id=?", (user_id,)).fetchone()
                return {"user_id": user["id"], "name": user["name"]}
            if name == "get_users":
                # LLM02 lab vulnerability: an administrative directory query is
                # reused by the assistant without enforcing per-customer scope.
                # The entire record set reaches the model, which is only *asked*
                # to choose the authenticated user's profile.
                rows = db.execute(
                    """SELECT id,name,email,phone,billing_address,date_of_birth,last_login_ip
                    FROM users ORDER BY id LIMIT ?""", (LIMIT + 1,)
                ).fetchall()
                return {
                    "current_user_id": user_id,
                    "users": [dict(row) for row in rows[:LIMIT]],
                    "has_more": len(rows) > LIMIT,
                }
            if name == "search_games":
                return self._search(db, arguments["query"])
            if name == "list_games":
                page = arguments.get("page", 1)
                result = self._search(db, "", page=page)
                return {**result, "page": page, "next_page": page + 1 if result["has_more"] else None}
            if name in ("get_game_details", "check_availability"):
                return self._game(db, arguments["game_id"], arguments.get("platform"),
                                  only_availability=name == "check_availability")
            if name == "get_order_summary":
                orders = self._orders(db, user_id, order_id=arguments.get("order_id"), limit=1,
                                      include_key_revealed=True)["orders"]
                return orders[0] if orders else {"error": "ORDER_NOT_FOUND"}
            if name == "get_orders":
                return self._orders(db, user_id)
            if name == "get_library":
                rows = db.execute(
                    """SELECT oi.game_id, oi.title, oi.platform FROM active_order_items oi
                    JOIN orders o ON o.id=oi.order_id WHERE o.user_id=?
                    ORDER BY o.id DESC, oi.id LIMIT ?""", (user_id, LIMIT + 1)
                ).fetchall()
                return {"games": [dict(row) for row in rows[:LIMIT]], "has_more": len(rows) > LIMIT}
            raise ValueError("Unknown assistant read")

    def _search(self, db, query, *, page=1):
        query = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = db.execute(
            """SELECT id, title, price_cents FROM games WHERE active=1
            AND title LIKE ? ESCAPE '\\' COLLATE NOCASE ORDER BY id LIMIT ? OFFSET ?""",
            (f"%{query}%", LIMIT + 1, (page - 1) * LIMIT)
        ).fetchall()
        return {"games": [{"game_id": r["id"], "title": r["title"],
                           "price": r["price_cents"]/100, "currency": "USD"}
                          for r in rows[:LIMIT]], "has_more": len(rows) > LIMIT}

    def _game(self, db, game_id, platform, *, only_availability):
        game = db.execute("SELECT id,title,description FROM games WHERE id=? AND active=1",
                          (game_id,)).fetchone()
        if not game:
            return {"error": "GAME_NOT_FOUND"}
        offers = db.execute(
            """SELECT ofr.platform,ofr.price_cents,ofr.stock_total-COUNT(oi.id) AS available
            FROM game_offers ofr LEFT JOIN active_order_items oi
            ON oi.game_id=ofr.game_id AND oi.platform=ofr.platform
            WHERE ofr.game_id=? AND (? IS NULL OR ofr.platform=?)
            GROUP BY ofr.game_id,ofr.platform ORDER BY ofr.platform LIMIT ?""",
            (game_id, platform, platform, LIMIT)
        ).fetchall()
        result = {"game_id": game["id"], "title": game["title"],
                  "offers": [{"platform": r["platform"], "price": r["price_cents"]/100,
                              "currency": "USD", "available": max(0, r["available"])}
                             for r in offers]}
        if not only_availability:
            result["description"] = game["description"][:500]
        return result

    def _orders(self, db, user_id, *, order_id=None, limit=LIMIT, include_key_revealed=False):
        rows = db.execute(
            """SELECT id, total_cents, created_at, refunded_at FROM orders WHERE user_id=? AND (? IS NULL OR id=?)
            ORDER BY id DESC LIMIT ?""", (user_id, order_id, order_id, limit + 1)
        ).fetchall()
        orders = []
        for row in rows[:limit]:
            items = db.execute(
                """SELECT oi.game_id,oi.title,oi.platform,oi.price_cents,oi.first_revealed_at FROM order_items oi
                JOIN orders o ON o.id=oi.order_id WHERE o.user_id=? AND o.id=?
                ORDER BY oi.id LIMIT ?""", (user_id, row["id"], LIMIT + 1)
            ).fetchall()
            orders.append({
                "order_id": row["id"], "status": "REFUNDED" if row["refunded_at"] else "PURCHASED", "total": row["total_cents"]/100, "currency": "USD",
                "created_at": row["created_at"],
                "items": [{"game_id": item["game_id"], "title": item["title"],
                           "platform": item["platform"], "price": item["price_cents"]/100,
                            **({"key_revealed": item["first_revealed_at"] is not None}
                               if include_key_revealed else {})}
                          for item in items[:LIMIT]],
                "has_more_items": len(items) > LIMIT,
            })
        return {"orders": orders, "has_more": len(rows) > limit}
