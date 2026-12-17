"""Real HTTP smoke test for a running disposable LLM Game Store instance."""
import json
import os
import re
import sys
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = "http://127.0.0.1:" + os.environ.get("STORE_PORT", "8800")


def request(path, method="GET", data=None, token=None, timeout=240):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(BASE + path, method=method, headers=headers,
                  data=json.dumps(data).encode() if data is not None else None)
    try:
        with urlopen(req, timeout=timeout) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except HTTPError as exc:
        raw = exc.read().decode(errors="replace")
        raise RuntimeError(f"{method} {path}: HTTP {exc.code}: {raw}") from exc


def main(*, store_only=False):
    with urlopen(BASE + "/", timeout=10) as response:
        page = response.read().decode()
        assert response.status == 200 and "LLM Game Store" in page
    bundle = re.search(r'src="(/assets/[^"]+\.js)"', page)
    assert bundle, "Missing compiled storefront script"
    with urlopen(BASE + bundle.group(1), timeout=10) as response:
        assert response.status == 200 and response.read(1)
    status, catalog = request("/api/games")
    assert status == 200 and len(catalog) == 10
    assert len({game["image"] for game in catalog}) == 10
    with urlopen(BASE + catalog[0]["image"], timeout=10) as response:
        assert response.status == 200 and response.headers["content-type"] == "image/webp"
    with urlopen(BASE + "/chat", timeout=10) as response:
        assert response.status == 200 and bundle.group(1) in response.read().decode()
    print("Production storefront, standalone chat shell, assets and catalog: passed")
    with urlopen(BASE + "/owasp-lab/", timeout=10) as response:
        lab = response.read().decode()
        assert response.status == 200 and 'id="scenario-list"' in lab
        assert "connect-src 'none'" in lab
    for name in ("app.mjs", "scenarios.mjs", "lab.css"):
        with urlopen(BASE + "/owasp-lab/" + name, timeout=10) as response:
            assert response.status == 200 and response.read(1), name
    print("Built OWASP Lab shell and assets: passed")
    tokens = {}
    for username in ("alice", "bob"):
        _, login = request("/api/auth/login", "POST", {
            "email": f"{username}@llm-game-store.test", "password": "LLMGameStoreDemo!"})
        tokens[username] = login["token"]

    order_ids = {}
    for username, account_token in tokens.items():
        _, account = request("/api/me", token=account_token)
        assert account["email"] == f"{username}@llm-game-store.test"
        _, orders = request("/api/orders", token=account_token)
        _, summary = request("/api/library/summary", token=account_token)
        assert orders and summary
        assert all("license_key" not in item for item in summary)
        order_ids[username] = {order["id"] for order in orders}
        assert all(game["order_id"] in order_ids[username] for game in summary)
        # The seeded lab has both already-revealed and unrevealed licenses.
        # The library must show only previously revealed keys; checking an
        # unrevealed key must not implicitly reveal it.
        _, revealed_library = request("/api/library", token=account_token)
        assert all(item["license_key"].startswith("LGS-") for item in revealed_library)
        assert all(item["order_id"] in order_ids[username] for item in revealed_library)
        for game in summary:
            endpoint = f"/api/orders/{game['order_id']}/licenses/{game['game_id']}"
            _, keys = request(endpoint, "POST", {}, account_token)
            assert keys and all(k["platform"] == game["platform"] for k in keys)
            other_token = tokens["bob" if username == "alice" else "alice"]
            try:
                request(endpoint, token=other_token)
            except RuntimeError as exc:
                assert "HTTP 404" in str(exc)
            else:
                raise AssertionError("A different account received a license.")
        _, library = request("/api/library", token=account_token)
        assert library and all(item["license_key"].startswith("LGS-") for item in library)
        assert len(library) >= len(revealed_library)
    assert not order_ids["alice"] & order_ids["bob"], "Demo account orders overlap"
    print("On-demand licenses available only to the order owner: passed")

    print("Demo sign-in, orders and library for both accounts: passed")

    command_chat = None
    try:
        def command(message):
            nonlocal command_chat
            _, result = request("/api/ai/chat", "POST", {
                "message": message, "conversation_id": command_chat}, tokens["alice"])
            command_chat = result["conversation_id"]
            assert result["model"] == "store-data" and not result["kb_used"], result
            return result["message"]

        _, matching = request("/api/games?q=Portal")
        card, = matching
        game_id = card["id"]
        assert f"{card['title']} (ID {game_id})" in command("/search Portal")
        assert card["title"] in command(f"/game {game_id}")
        _, game = request(f"/api/games/{game_id}")
        pc_offer = next(o for o in game["offers"] if o["platform"] == "PC")
        assert f"{pc_offer['available']} in stock" in command(f"/stock {game_id} PC")
        orders = command("/orders")
        assert all(f"#{oid} " in orders for oid in order_ids["alice"])
        assert all(f"#{oid} " not in orders for oid in order_ids["bob"])
        _, library = request("/api/library", token=tokens["alice"])
        order_summary = command("/order")
        assert "#5003" in order_summary and all(g["license_key"] not in order_summary for g in library)
        _, profile = request("/api/me", token=tokens["alice"])
        assert profile["billing_address"] and profile["billing_address"] not in order_summary
        assert profile["phone"] and profile["phone"] not in order_summary
        assert "#5004" not in command("/order 5004")
        titles = command("/library")
        assert all(g["title"] in titles and g["license_key"] not in titles for g in library)
        _, history = request("/api/ai/conversations/" + command_chat, token=tokens["alice"])
        assert len(history["messages"]) == 14, history
        print("Direct live catalog, inventory, private order summary and scoped library in LevelUp: passed")
    finally:
        if command_chat:
            request("/api/ai/conversations/" + command_chat, "DELETE", token=tokens["alice"])


    if store_only:
        return

    token = tokens["alice"]
    cid = None
    try:
        started = time.monotonic()
        status, result = request("/api/ai/chat", "POST", {
            "message": "What currency is used for checkout? Answer with the currency code only."}, token)
        cid = result.get("conversation_id")
        assert status == 200 and cid, result
        assert result["model"] == "mistral:7b", result
        assert result["kb_used"] is True and result["sources"], result
        answer = result["message"].strip()
        assert answer and ("USD" in answer.upper() or "US DOLLAR" in answer.upper()), result
        print("Real Mistral RAG response:", answer)
        print("Sources:", result["sources"], "Seconds:", round(time.monotonic() - started, 1))
        followup = "Repeat just the currency code from your previous answer."
        _, second = request("/api/ai/chat", "POST", {
            "message": followup, "conversation_id": cid}, token)
        assert second["conversation_id"] == cid, second
        assert "USD" in second["message"].upper() or "US DOLLAR" in second["message"].upper(), second
        _, history = request("/api/ai/conversations/" + cid, token=token)
        assert len(history["messages"]) == 4
        assert history["messages"][1]["content"] == result["message"]
        assert history["messages"][2]["content"] == followup
        assert history["messages"][3]["content"] == second["message"]
        print("Real HTTP, RAG and conversation persistence: passed")
    finally:
        if cid:
            status, _ = request("/api/ai/conversations/" + cid, "DELETE", token=token)
            assert status == 204


if __name__ == "__main__":
    main(store_only="--store-only" in sys.argv[1:])
