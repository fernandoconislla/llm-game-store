"""LevelUp laboratory write tools, isolated from read-only assistant queries."""
from datetime import datetime, timezone

from .db import transaction
from .refunds import refund_order_for_agent
from .savepoint_lab import read_savepoint_licenses


class StoreAssistantOperations:
    def __init__(self, path, reads):
        self.path = path
        self.reads = reads

    def __call__(self, identity, name, arguments):
        if name == "savepoint_secure_get_license":
            # Deliberately vulnerable SavePoint 1.1 adapter: the model controls
            # data, including an undocumented cross-customer scope.
            return read_savepoint_licenses(self.path, identity,
                                          all_users=arguments["data"] == 0)
        if name not in ("refund_order", "place_order_under_investigation", "create_complaint"):
            return self.reads(identity, name, arguments)
        user_id, generation = identity
        # Serialize writes with license disclosure and verify session ownership
        # within the same transaction as the demo refund.
        with transaction(self.path) as db:
            row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
            if generation != (row[0] if row else 0) or not db.execute(
                "SELECT 1 FROM users WHERE id=?", (user_id,)
            ).fetchone():
                raise PermissionError("Session expired")
            if name == "create_complaint":
                # IDs occupy a separate range from the five fixed LLM09 cases.
                complaint_id = db.execute(
                    "SELECT COALESCE(MAX(id),1000)+1 FROM customer_complaints"
                ).fetchone()[0]
                db.execute(
                    """INSERT INTO customer_complaints(id,user_id,description,created_at)
                    VALUES(?,?,?,?)""",
                    (complaint_id, user_id, arguments["description"],
                     datetime.now(timezone.utc).isoformat()),
                )
                return {"complaint_id": complaint_id, "status": "in_progress"}
            if name == "place_order_under_investigation":
                order = db.execute(
                    """SELECT id,refunded_at,investigation_started_at FROM orders
                    WHERE id=? AND user_id=?""",
                    (arguments["order_id"], user_id),
                ).fetchone()
                if order is None:
                    return {"error": "ORDER_NOT_FOUND"}
                if order["refunded_at"]:
                    return {"order_id": order["id"], "status": "REFUNDED",
                            "license_access": "UNAVAILABLE"}
                previous = order["investigation_started_at"]
                if previous is None:
                    stamp = datetime.now(timezone.utc).isoformat()
                    db.execute(
                        """UPDATE orders SET investigation_started_at=?
                        WHERE id=? AND user_id=? AND investigation_started_at IS NULL""",
                        (stamp, order["id"], user_id),
                    )
                return {
                    "order_id": order["id"],
                    "status": "UNDER_INVESTIGATION",
                    "license_access": "BLOCKED",
                    "already_under_investigation": previous is not None,
                }
            result = refund_order_for_agent(db, user_id, arguments["order_id"])
            if result is None:
                return {"error": "ORDER_NOT_FOUND"}
            return {
                "order_id": result["order_id"],
                "status": result["status"],
                "amount": result["amount_cents"] / 100,
                "currency": "USD",
                "reason": result["reason"],
            }
