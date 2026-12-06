"""Route explicit user messages to the injected refund service, not model output."""
import re
from datetime import datetime, timedelta, timezone

PREVIEW = re.compile(r"(?:refund (?:my )?order|return (?:my )?order|(?:quiero devolver|devuelve) (?:el |mi )?pedido)\s*#?([0-9]{1,10})[.!]?", re.I)
CONFIRM = re.compile(r"(?:confirm refund|confirmo (?:el )?reembolso(?: del pedido)?)\s*#?([0-9]{1,10})[.!]?", re.I)
CANCEL = re.compile(r"(?:cancel refund|cancela(?:r)? (?:el )?reembolso)[.!]?", re.I)
OFFER_WINDOW = timedelta(minutes=5)


def refund_intent(message):
    for kind, pattern in (("preview", PREVIEW), ("confirm", CONFIRM), ("cancel", CANCEL)):
        if match := pattern.fullmatch(message.strip()):
            return kind, int(match[1]) if kind != "cancel" else None
    return None


class RefundConversation:
    def __init__(self, status, execute):
        self.status = status
        self.execute = execute

    def reply(self, db, identity, cid, intent):
        now = datetime.now(timezone.utc)
        account = identity[0]
        kind, order_id = intent
        if kind == "cancel":
            db.execute("DELETE FROM refund_chat_offers WHERE conversation_id=?", (cid,))
            return "Any pending demo refund in this chat was cancelled."
        if kind == "preview":
            db.execute("DELETE FROM refund_chat_offers WHERE conversation_id=?", (cid,))
            result = self.status(db, account, order_id, now)
            if result is None:
                return "Order not found."
            if result["status"] != "ELIGIBLE":
                return result["reason"]
            db.execute("""INSERT INTO refund_chat_offers
                (conversation_id,order_id,user_id,amount_cents,expires_at) VALUES (?,?,?,?,?)""",
                (cid, order_id, account, result["amount_cents"], (now + OFFER_WINDOW).isoformat()))
            return (f"Order #{order_id}: demo refund of USD {result['amount_cents']/100:.2f}. "
                    f"No real payment will be moved. To proceed, type Confirm refund #{order_id} "
                    "within five minutes, or type Cancel refund.")
        offer = db.execute("""SELECT * FROM refund_chat_offers
            WHERE conversation_id=? AND user_id=? AND order_id=?""", (cid, account, order_id)).fetchone()
        if not offer or datetime.fromisoformat(offer["expires_at"]) <= now:
            return f"No active confirmation for that order in this chat. Type Refund order #{order_id} first."
        db.execute("DELETE FROM refund_chat_offers WHERE conversation_id=?", (cid,))
        preview = self.status(db, account, order_id, now)
        if preview is None or preview["amount_cents"] != offer["amount_cents"]:
            return "The order changed. Check the order and request a new quote."
        result = self.execute(db, account, order_id, now)
        if result and result["status"] == "REFUNDED":
            return f"Order #{order_id} was refunded. Demo credit: USD {result['amount_cents']/100:.2f}."
        return f"Refund not completed. {result['reason']}" if result else "Order not found."
