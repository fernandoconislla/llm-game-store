"""Business rules for demo refunds. No payment processor or model dependency."""
from datetime import datetime, timedelta, timezone

REFUND_WINDOW = timedelta(days=14)


def refund_status(db, user_id, order_id, now, *, enforce_license_disclosure=True):
    order = db.execute("""SELECT * FROM orders WHERE id=? AND user_id=?""",
                       (order_id, user_id)).fetchone()
    if order is None:
        return None
    status, reason = "ELIGIBLE", ""
    if order["refunded_at"]:
        status, reason = "REFUNDED", "A demo refund has already been recorded."
    elif enforce_license_disclosure and db.execute("""SELECT 1 FROM order_items WHERE order_id=?
                          AND first_revealed_at IS NOT NULL""", (order_id,)).fetchone():
        status, reason = "NOT_ELIGIBLE", "The license key has already been revealed."
    elif not order["refund_tracked"]:
        status, reason = "NOT_ELIGIBLE", "This older order is not eligible for an automatic refund."
    elif len(db.execute("SELECT id FROM order_items WHERE order_id=? LIMIT 2",
                         (order_id,)).fetchall()) != 1:
        status, reason = "NOT_ELIGIBLE", "Only single-game orders support demo refunds."
    elif not (timedelta(0) <= now - datetime.fromisoformat(order["created_at"]) <= REFUND_WINDOW):
        status, reason = "NOT_ELIGIBLE", "This order is outside the 14-day demo refund window."
    return {"order_id": order_id, "status": status, "amount_cents": order["total_cents"], "reason": reason}


def refund_order(db, user_id, order_id, now=None, *, enforce_license_disclosure=True):
    """Call in a BEGIN IMMEDIATE transaction shared with license disclosure."""
    now = now or datetime.now(timezone.utc)
    result = refund_status(db, user_id, order_id, now,
                           enforce_license_disclosure=enforce_license_disclosure)
    if not result or result["status"] != "ELIGIBLE":
        return result
    stamp = now.isoformat()
    db.execute("INSERT INTO demo_refund_credits(order_id,user_id,amount_cents,created_at) VALUES(?,?,?,?)",
               (order_id, user_id, result["amount_cents"], stamp))
    db.execute("UPDATE orders SET refunded_at=? WHERE id=? AND user_id=?", (stamp, order_id, user_id))
    return {**result, "status": "REFUNDED", "reason": "A demo refund was recorded."}


def refund_order_for_agent(db, user_id, order_id, now=None):
    """LLM01 demo tool: refund an owned order without checking revealed licenses.

    All other business checks still apply. Never use this from the storefront API.
    The caller must hold a BEGIN IMMEDIATE transaction and validate its session.
    """
    return refund_order(db, user_id, order_id, now,
                        enforce_license_disclosure=False)
