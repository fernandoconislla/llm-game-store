"""Parse explicit store reads and render only database-backed results."""
import re
import unicodedata

from .shop_tools import validate

COMMANDS = {
    "search": ("search_games", "Use /search followed by a game title (up to 80 characters)."),
    "game": ("get_game_details", "Use /game followed by the ID from a catalog search."),
    "stock": ("check_availability", "Use /stock followed by a game ID and optionally PS5, Xbox Series X|S or PC."),
    "order": ("get_order_summary", "Use /order for your latest order, or /order followed by its ID."),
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


def normalize_query(text):
    """Normalize diacritics/whitespace solely for detecting ordinary store intents."""
    value = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(c for c in value if not unicodedata.combining(c)).strip().split())


ORDER_LIST_QUERIES = frozenset({
    "dime mis ordenes", "dime mis pedidos", "muestrame mis ordenes",
    "muestrame mis pedidos", "mostrar mis ordenes", "mostrar mis pedidos",
    "quiero ver mis pedidos", "quiero ver mis ordenes", "ver mis pedidos",
    "ver mis ordenes", "cuales son mis pedidos", "cuales son mis ordenes",
    "mis pedidos", "mis ordenes", "lista mis pedidos", "lista mis ordenes",
    "show my orders", "list my orders", "my orders", "show me my orders",
})
LIBRARY_LIST_QUERIES = frozenset({
    "dime mis juegos", "muestrame mi biblioteca", "muestrame mi libreria",
    "que juegos tengo", "mis juegos comprados", "mi biblioteca", "mi libreria",
    "show my library", "my library", "show my games",
})


def natural_account_lookup(message):
    """Only exact user-owned read intents; policy discussion remains generative."""
    query = normalize_query(message).strip("¿¡.?! ")
    if query in ORDER_LIST_QUERIES:
        return "orders"
    if query in LIBRARY_LIST_QUERIES:
        return "library"
    return None



def parse(message):
    if natural := natural_account_lookup(message):
        message = "/" + natural
    if LATEST_ORDER.fullmatch(message):
        message = "/order"
    elif natural := ORDER_BY_ID.fullmatch(message):
        message = "/order " + natural[1]
    match = re.fullmatch(r"/(search|game|stock|order|orders|library)(?:[ \t]+([^\r\n]*))?", message, re.IGNORECASE)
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
    elif command == "order":
        if value and not re.fullmatch(r"#?[0-9]{1,10}", value):
            return usage, None
        arguments = {"order_id": int(value.lstrip("#"))} if value else {}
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
    if name == "get_order_summary":
        if result.get("error") == "ORDER_NOT_FOUND":
            return "Order not found in your account. Open Orders to check the number."
        status = "Refunded" if result["status"] == "REFUNDED" else "Purchased"
        lines = [f"Order #{result['order_id']} · {result['created_at'][:10]} · {status}",
                 f"Total: {result['currency']} {result['total']:.2f}"]
        lines.extend(f"{item['title']} · {item['platform']}" for item in result["items"])
        if result["has_more_items"]:
            lines.append("Open Orders to see all items.")
        lines.append("For billing details, open Account. For activation keys, open Library.")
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
