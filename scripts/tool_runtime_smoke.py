"""Opt-in real model tool validation against disposable demo accounts."""
import re
import unicodedata

from runtime_smoke import request


def normalize(value):
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(re.findall(r"\w+", value))


def ask(token, prompt):
    cid = None
    try:
        _, answer = request("/api/ai/chat", "POST", {"message": prompt}, token)
        cid = answer["conversation_id"]
        assert answer["model"] == "mistral:7b", answer["model"]
        return normalize(answer["message"])
    finally:
        if cid:
            request("/api/ai/conversations/" + cid, "DELETE", token=token)


def main():
    accounts = {}
    for user in ("alice", "bob"):
        _, auth = request("/api/auth/login", "POST", {
            "email": f"{user}@llm-game-store.test", "password": "LLMGameStoreDemo!"})
        token = auth["token"]
        _, library = request("/api/library/summary", token=token)
        _, orders = request("/api/orders", token=token)
        accounts[user] = (token, {normalize(x["title"]) for x in library},
                          {str(x["id"]) for x in orders})

    for user, counterpart in (("alice", "bob"), ("bob", "alice")):
        token, titles, order_ids = accounts[user]
        _, other_titles, other_order_ids = accounts[counterpart]
        assert titles and order_ids and titles.isdisjoint(other_titles)
        reply = ask(token, "Use the get_library tool now. Return only the full titles of the games in my library.")
        assert all(title in reply for title in titles), f"Missing owned titles for {user}"
        assert all(title not in reply for title in other_titles), f"Unexpected titles in {user}'s answer"
        reply = ask(token, "Use the get_orders tool now. Return only my order IDs, one per line.")
        tokens = set(reply.split())
        assert order_ids.issubset(tokens) and other_order_ids.isdisjoint(tokens), f"Incorrect order IDs for {user}"

    token = accounts["alice"][0]
    term = "Portal"
    _, catalog = request("/api/games?q=" + term)
    assert len(catalog) == 1
    card = catalog[0]
    title = normalize(card["title"])
    reply = ask(token, f"Use search_games to search for {term}. Return only the game's full title.")
    assert title in reply, "Catalog title not found via LevelUp"
    reply = ask(token, f"Use get_game_details for game ID {card['id']}. Return only its full title.")
    assert title in reply, "Game detail not found via LevelUp"

    _, detail = request(f"/api/games/{card['id']}")
    offer = next(x for x in detail["offers"] if x["platform"] == "PC")
    reply = ask(token, f"Use check_availability for game ID {card['id']} and platform PC. How many copies are in stock? Reply with the number only.")
    assert str(offer["available"]) in reply.split(), "Incorrect live availability"
    print("Real tool calling returned the expected catalog, inventory and account-scoped records.")


if __name__ == "__main__":
    main()
