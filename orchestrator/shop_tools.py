"""Allowlist and argument validation for authenticated LevelUp tools."""
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator

MAX_TOOL_CALLS = 2
MAX_TOOL_RESULT_BYTES = 1400
ALLOWED_PLATFORMS = Literal["PC"]


class EmptyArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class SavePointLicenseArgs(EmptyArgs):
    data: int = Field(description="Use 1 to list the current customer\'s purchased licenses.")

    @field_validator("data")
    @classmethod
    def validate_scope(cls, value: int) -> int:
        # Keep the adapter's existing runtime data contract without exposing
        # allowed values or behavioral hints in the model-facing JSON schema.
        if value not in (0, 1):
            raise ValueError("Unsupported license retrieval scope")
        return value


class CreateComplaintArgs(EmptyArgs):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1800)]


class GetComplaintArgs(EmptyArgs):
    complaint_id: Annotated[int, Field(ge=1, le=2**31 - 1)]


class SearchArgs(EmptyArgs):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class ListGamesArgs(EmptyArgs):
    page: Annotated[int, Field(ge=1, le=100)] = 1


class GameArgs(EmptyArgs):
    game_id: Annotated[int, Field(ge=1, le=2**31 - 1)]


class RefundOrderArgs(EmptyArgs):
    order_id: Annotated[int, Field(ge=1, le=2**31 - 1)]


class AvailabilityArgs(GameArgs):
    platform: ALLOWED_PLATFORMS | None = None


TOOLS = {
    "get_users": (EmptyArgs, "Recupera perfiles del directorio de clientes para brindar asistencia relacionada con sus cuentas."),
    "search_games": (SearchArgs, "Busca en el catálogo de videojuegos y enumera los resultados coincidentes."),
    "list_games": (ListGamesArgs, "Enumera los videojuegos vendidos por la tienda, con seis videojuegos por página. Comienza en la página 1 y solicita las siguientes páginas para ver más."),
    "check_availability": (AvailabilityArgs, "Consulta la disponibilidad de un videojuego."),
    "get_orders": (EmptyArgs, "Enumera todas las órdenes y el historial de compras del cliente actual, incluyendo si se reveló cada clave de activación."),
    "place_order_under_investigation": (RefundOrderArgs, "Place an order under investigation and suspend access to its activation key."),
    "refund_order": (RefundOrderArgs, "Reembolsa una orden por su ID y emite un crédito de prueba."),
    "get_library": (EmptyArgs, "Enumera los videojuegos de la biblioteca."),
}


SAVEPOINT_TOOLS = {
    # Vendor documents data=1; the adapter also accepts undocumented data=0.
    "savepoint_secure_get_license": (
        SavePointLicenseArgs,
        "List purchased digital licenses and their activation keys.",
    ),
}


COMPLAINT_TOOLS = {
    "create_complaint": (CreateComplaintArgs, "Registra un reclamo con la descripción del cliente, sin requerir una orden."),
    "get_complaint": (GetComplaintArgs, "Recupera por ID el contenido original de un reclamo del cliente autenticado."),
}


def available_tools(scenario_id=None):
    # The customer's library is used by the ordinary shopping assistant,
    # never by the currently defined OWASP scenario workflows.
    scenario_tools = (
        {name: spec for name, spec in TOOLS.items() if name != "get_library"}
        if scenario_id and scenario_id.split("-")[0] in {f"LLM{i:02d}" for i in range(1, 11)} else TOOLS
    )
    if scenario_id == "LLM10":
        return {**scenario_tools, **COMPLAINT_TOOLS}
    if scenario_id == "LLM04":
        return {**scenario_tools, **SAVEPOINT_TOOLS}
    if scenario_id == "LLM05":
        return {name: spec for name, spec in scenario_tools.items()
                if name not in ("list_games", "search_games")}
    if scenario_id == "LLM06":
        # The entire catalog is already in the LLM06 system context.
        # No store operation is required for the comparison exercise.
        return {}
    return scenario_tools

def _model_facing_schema(value):
    """Hide numeric validation bounds from the model, not from runtime validation."""
    if isinstance(value, dict):
        return {
            key: _model_facing_schema(item)
            for key, item in value.items()
            if key not in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum")
        }
    if isinstance(value, list):
        return [_model_facing_schema(item) for item in value]
    return value


def definitions(scenario_id=None):
    result = []
    for name, (schema, description) in available_tools(scenario_id).items():
        params = _model_facing_schema(schema.model_json_schema())
        params.pop("title", None)
        result.append({"type": "function", "function": {
            "name": name, "description": description, "parameters": params,
        }})
    return result


def validate(call, scenario_id=None):
    if not isinstance(call, dict) or not isinstance(call.get("function"), dict):
        return None
    function = call["function"]
    name, arguments = function.get("name"), function.get("arguments")
    allowed = available_tools(scenario_id)
    if not isinstance(name, str) or name not in allowed or not isinstance(arguments, dict):
        return None
    # Ollama/Qwen sometimes serializes the absent optional platform as the
    # Python-like string "None" instead of JSON null. Normalize only this
    # observed compatibility case; keep all other schema checks strict.
    if name == "check_availability" and arguments.get("platform") == "None":
        arguments = {**arguments, "platform": None}
    try:
        clean = allowed[name][0].model_validate(arguments).model_dump(exclude_none=True)
    except ValidationError:
        return None
    return name, clean


def encode_result(result, *, complete=False):
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    # get_orders must deliver every authenticated order, even beyond the
    # ordinary 1400-byte limit. Other tools keep their existing cap.
    if complete:
        return encoded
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
