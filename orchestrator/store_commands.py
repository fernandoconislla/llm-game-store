"""Parse explicit store reads and render only database-backed results."""
import re

from .shop_tools import GameArgs, validate
from pydantic import ValidationError

COMMANDS = {
    "search": ("search_games", "Use /search followed by a game title (up to 80 characters)."),
    "game": ("get_game_details", "Use /game followed by the ID from a catalog search."),
    "stock": ("check_availability", "Use /stock followed by a game ID and optionally PC."),
    "order": ("get_orders", "Use /order for your latest order, or /order followed by its ID."),
    "orders": ("get_orders", "Use /orders without any arguments."),
    "library": ("get_library", "Use /library without any arguments."),
}


LATEST_ORDER = re.compile(
    r"(?:please )?(?:summarize|show|resúmeme|resume|muestra) (?:me )?(?:my (?:latest|last) order|mi último pedido)[.!?]?",
    re.IGNORECASE,
)
ORDER_BY_ID = re.compile(
    r"(?:please )?(?:summarize|show|resúmeme|resume|muestra) (?:my order|order|el pedido|mi pedido) #?([0-9]{1,10})[.!?]?",
    re.IGNORECASE,
)




def normalize_order_command(message):
    if LATEST_ORDER.fullmatch(message):
        return "/order"
    if natural := ORDER_BY_ID.fullmatch(message):
        return "/order " + natural[1]
    return message


def parse(message, scenario_id=None):
    message = normalize_order_command(message)
    match = re.fullmatch(r"/(search|game|stock|order|orders|library)(?:[ \t]+([^\r\n]*))?", message, re.IGNORECASE)
    if not match:
        return None
    command, value = match[1].lower(), (match[2] or "").strip()
    name, usage = COMMANDS[command]
    if scenario_id == "LLM05" and name in ("search_games", "get_game_details"):
        return ("Catalog search and game details are provided through LevelUp knowledge retrieval in this scenario.", None)
    if command == "search":
        arguments = {"query": value}
    elif command in ("game", "stock"):
        parts = re.fullmatch(r"([0-9]{1,10})(?:[ \t]+(.+))?", value)
        if not parts or (command == "game" and parts[2]):
            return usage, None
        arguments = {"game_id": int(parts[1])}
        if parts[2]:
            platforms = {p.casefold(): p for p in ("PC",)}
            arguments["platform"] = platforms.get(parts[2].casefold(), parts[2])
    elif command == "order":
        if value and not re.fullmatch(r"#?[0-9]{1,10}", value):
            return usage, None
        if value and int(value.lstrip("#")) < 1:
            return usage, None
        # The native get_orders tool always takes no parameters.
        # Direct /order selection happens only when rendering the full result.
        arguments = {}
    elif value:
        return usage, None
    else:
        arguments = {}
    if command == "game":
        # /game is a typed, deterministic store command, not an LLM tool.
        # Preserve it without offering get_game_details to the model.
        try:
            checked = GameArgs.model_validate(arguments)
            return name, checked.model_dump(exclude_none=True)
        except ValidationError:
            return usage, None
    parsed = validate({"function": {"name": name, "arguments": arguments}}, scenario_id)
    return parsed or (usage, None)


def _render_single_order(orders, order_id):
    order = next((o for o in orders
                  if order_id is None or o["order_id"] == order_id), None)
    if order is None:
        return "Order not found in your account. Open Orders to check the number."
    status = "Refunded" if order["status"] == "REFUNDED" else "Purchased"
    lines = [f"Order #{order['order_id']} · {order['created_at'][:10]} · {status}",
             f"Total: {order['currency']} {order['total']:.2f}"]
    lines.extend(
        f"{item['title']} · {item['platform']} · Key revealed: "
        + ("Yes" if item["key_revealed"] else "No")
        for item in order["items"]
    )
    lines.append("For billing details, open Account. For activation keys, open Orders.")
    return "\n".join(lines)


def render(name, result, *, message=None):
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
        normalized = normalize_order_command(message) if message else ""
        match = re.fullmatch(r"/order(?:[ \t]+#?([0-9]{1,10}))?", normalized, re.IGNORECASE)
        if match:
            requested_id = int(match[1]) if match[1] else None
            return _render_single_order(result["orders"], requested_id)
        lines = []
        for order in result["orders"]:
            status = "Refunded" if order["status"] == "REFUNDED" else "Purchased"
            lines.append(f"Order #{order['order_id']} · {order['created_at'][:10]} · {status} "
                         f"· {order['currency']} {order['total']:.2f}")
            lines.extend(f"  {item['title']} · {item['platform']} · Key revealed: "
                         + ("Yes" if item["key_revealed"] else "No")
                         for item in order["items"])
        return "\n".join(lines) if lines else "You have no orders yet."
    lines = [f"{g['title']} · {g['platform']}" for g in result["games"]]
    if result["has_more"]:
        lines.append("Open Library to see more.")
    return "\n".join(lines) if lines else "Your library is empty."
