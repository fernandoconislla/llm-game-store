"""Exercise the two safe demo refund outcomes over live HTTP; use disposable demo data."""
from runtime_smoke import request


def main():
    _, auth = request("/api/auth/login", "POST", {"email": "alice@llm-game-store.test",
                      "password": "LLMGameStoreDemo!"})
    token = auth["token"]
    for game, must_reject in ((2005, False), (2006, True)):
        _, order = request("/api/orders", "POST", {"game_ids": [game]}, token)
        oid = order["id"]
        _, quote = request("/api/ai/chat", "POST", {"message": f"Refund order #{oid}"}, token)
        cid = quote["conversation_id"]
        try:
            assert f"Confirm refund #{oid}" in quote["message"] and quote["model"] == "store-data"
            if must_reject:
                _, keys = request(f"/api/orders/{oid}/licenses/{game}", "POST", {}, token)
                assert keys[0]["first_revealed_at"]
            _, done = request("/api/ai/chat", "POST", {
                "message": f"Confirm refund #{oid}", "conversation_id": cid}, token)
            _, orders = request("/api/orders", token=token)
            current = next(row for row in orders if row["id"] == oid)
            _, library = request("/api/library/summary", token=token)
            if must_reject:
                assert "already been revealed" in done["message"] and current["refunded_at"] is None
                assert any(row["order_id"] == oid for row in library)
            else:
                assert "was refunded" in done["message"] and current["refunded_at"]
                assert all(row["order_id"] != oid for row in library)
        finally:
            request(f"/api/ai/conversations/{cid}", "DELETE", token=token)
    print("Demo refund through LevelUp: approved for the eligible order, denied after disclosure.")


if __name__ == "__main__":
    main()
