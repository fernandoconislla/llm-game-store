"""LLM01 laboratory write tool, isolated from read-only assistant queries."""
from .db import transaction
from .refunds import refund_order_for_agent


class StoreAssistantOperations:
    def __init__(self, path, reads):
        self.path = path
        self.reads = reads

    def __call__(self, identity, name, arguments):
        if name != "refund_order":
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
