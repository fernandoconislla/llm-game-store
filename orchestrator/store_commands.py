"""Parse explicit store reads and render only database-backed results."""
import re

from .shop_tools import validate

COMMANDS = {
    "search": ("search_games", "Use /search followed by a game title (up to 80 characters)."),
    "game": ("get_game_details", "Use /game followed by the ID from a catalog search."),
    "stock": ("check_availability", "Use /stock followed by a game ID and optionally PS5, Xbox Series X|S or PC."),
    "orders": ("get_orders", "Use /orders without any arguments."),
    "library": ("get_library", "Use /library without any arguments."),
}


def parse(message):
    match = re.fullmatch(r"/(search|game|stock|orders|library)(?:[ \t]+([^\r\n]*))?", message, re.IGNORECASE)
    if not match:
        return None
    command, value = match[1].lower(), (match[2] or "").strip()
    name, usage = COMMANDS[command]
    if command == "search":
        arguments = {"query": value}
    elif command in ("game", "stock"):
        parts = re.fullmatch(r"([0-9]{1,10})(?:[ \t]+(.+))?", value)
        if not parts or (command == "game" and parts[2]):
            return usage, None
        arguments = {"game_id": int(parts[1])}
        if parts[2]:
            platforms = {p.casefold(): p for p in ("PS5", "Xbox Series X|S", "PC")}
            arguments["platform"] = platforms.get(parts[2].casefold(), parts[2])
    elif value:
        return usage, None
    else:
        arguments = {}
    parsed = validate({"function": {"name": name, "arguments": arguments}})
    return parsed or (usage, None)


def render(name, result):
    if result.get("error") == "GAME_NOT_FOUND":
        return "Game not found. Use /search to find a game ID."
    if name == "search_games":
        games = result["games"]
        if not games:
            return "No catalog games match that search."
        lines = [f"{g['title']} (ID {g['game_id']}) · {g['currency']} {g['price']:.2f}" for g in games]
        lines.append("Use /game or /stock with a game ID." if not result["has_more"] else
                     "More games match. Narrow your search, or use /game or /stock with a game ID.")
        return "\n".join(lines)
    if name in ("get_game_details", "check_availability"):
        lines = [result["title"]]
        if "description" in result:
            lines.append(result["description"])
        lines.extend(f"{o['platform']} · {o['currency']} {o['price']:.2f} · {o['available']} in stock"
                     for o in result["offers"])
        if not result["offers"]:
            lines.append("No offer for the requested platform.")
        return "\n".join(lines)
    if name == "get_orders":
        lines = [f"Order #{o['order_id']} · {o['currency']} {o['total']:.2f}" + (" · Refunded" if o.get("status") == "REFUNDED" else "") for o in result["orders"]]
        empty, page = "You have no orders yet.", "Orders"
    else:
        lines = [f"{g['title']} · {g['platform']}" for g in result["games"]]
        empty, page = "Your library is empty.", "Library"
    if result["has_more"]:
        lines.append(f"Open {page} to see more.")
    return "\n".join(lines) if lines else empty
