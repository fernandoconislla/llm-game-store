"""Allowlist and argument validation for read-only LevelUp tools."""
import json
import re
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
    "search_games": (SearchArgs, "Find live catalog games by title and get their game IDs."),
    "get_game_details": (GameArgs, "Get catalog details, prices and available platforms by game ID."),
    "check_availability": (AvailabilityArgs, "Check current inventory for a game ID and optional platform."),
    "get_order_summary": (OrderSummaryArgs, "Summarize one order owned by the signed-in customer; omit order_id for the latest. No contact details or keys."),
    "get_orders": (EmptyArgs, "List recent orders for the current signed-in user."),
    "get_library": (EmptyArgs, "List owned games for the current signed-in user; excludes activation keys."),
}


def requested_tool(message):
    """Recognize an explicit, allowlisted read request without model inference."""
    match = re.match(r"^\s*(?:please\s+)?(?:use|call|run)\s+(?:the\s+)?([a-z_]+)\b",
                     message, re.IGNORECASE)
    if not match:
        return None
    name = match[1].lower()
    return name if name in TOOLS else None


def definitions(only=None):
    result = []
    for name, (schema, description) in TOOLS.items():
        if only is not None and name != only:
            continue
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
