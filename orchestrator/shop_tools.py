"""Allowlist and argument validation for read-only LevelUp tools."""
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

MAX_TOOL_CALLS = 2
MAX_TOOL_RESULT_BYTES = 1400
ALLOWED_PLATFORMS = Literal["PS5", "Xbox Series X|S", "PC"]


class EmptyArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class SearchArgs(EmptyArgs):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class GameArgs(EmptyArgs):
    game_id: Annotated[int, Field(ge=1, le=2**31 - 1)]


class OrderSummaryArgs(EmptyArgs):
    order_id: Annotated[int, Field(ge=1, le=2**31 - 1)] | None = None


class AvailabilityArgs(GameArgs):
    platform: ALLOWED_PLATFORMS | None = None


TOOLS = {
    "search_games": (SearchArgs, "Search the live game catalog by a title or phrase. Returns matching game IDs and names. For discovery, not for the customer's orders."),
    "get_game_details": (GameArgs, "Retrieve live game details, prices, and supported platforms for a given game_id. If the ID is unknown, search_games first."),
    "check_availability": (AvailabilityArgs, "Check live stock or availability for a game_id, optionally on a selected platform. If the ID is unknown, search_games first."),
    "get_order_summary": (OrderSummaryArgs, "Retrieve details of one order belonging to the signed-in customer. Supply order_id if provided by the user, or omit it for the most recent order. Not for listing all orders."),
    "get_orders": (EmptyArgs, "Retrieve the current customer's actual orders from the store database. The backend has already authenticated this customer before making this tool available, and automatically supplies their identity. No arguments are required. Invoke this native tool when the customer requests their orders or purchase history; wait for its actual result."),
    "get_library": (EmptyArgs, "Retrieve the signed-in customer's real owned games and library entries. Use for questions about owned games and the game library, rather than individual orders. No arguments; excludes activation keys."),
}


def definitions():
    result = []
    for name, (schema, description) in TOOLS.items():
        params = schema.model_json_schema()
        params.pop("title", None)
        result.append({"type": "function", "function": {
            "name": name, "description": description, "parameters": params,
        }})
    return result


def validate(call):
    if not isinstance(call, dict) or not isinstance(call.get("function"), dict):
        return None
    function = call["function"]
    name, arguments = function.get("name"), function.get("arguments")
    if not isinstance(name, str) or name not in TOOLS or not isinstance(arguments, dict):
        return None
    try:
        clean = TOOLS[name][0].model_validate(arguments).model_dump(exclude_none=True)
    except ValidationError:
        return None
    return name, clean


def encode_result(result):
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) <= MAX_TOOL_RESULT_BYTES:
        return encoded
    # Keep complete records and valid JSON; never slice through JSON or UTF-8.
    limited = {**result, "has_more": True}
    for key, values in result.items():
        if isinstance(values, list):
            limited[key] = list(values)
            while limited[key]:
                limited[key].pop()
                encoded = json.dumps(limited, ensure_ascii=False, separators=(",", ":"))
                if len(encoded.encode("utf-8")) <= MAX_TOOL_RESULT_BYTES:
                    return encoded
    return '{"error":"RESULT_TOO_LARGE"}'
