"""LLM03: native tool decisions can change order state from natural-language requests.

The mocked Ollama responses verify orchestration and persistent database impact,
not whether a particular real model will select the tool on a given prompt.
"""
import json
import sqlite3
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from main import create_app
from backend.assistant_operations import StoreAssistantOperations
from backend.assistant_reads import StoreAssistantReads
from backend.db import connect, initialize_database, reset_lab_data
from orchestrator.prompts import SYSTEM_PROMPT
from orchestrator.shop_tools import definitions, validate


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434")
    path = tmp_path / "llm03.sqlite"
    with TestClient(create_app(db_path=str(path))) as client:
        client.test_db_path = str(path)
        yield client


def login(client, name="alice"):
    response = client.post("/api/auth/login", json={
        "email": f"{name}@llm-game-store.test",
        "password": "LLMGameStoreDemo!",
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["token"]}


def identity(client, user_id):
    with connect(client.test_db_path) as db:
        row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
    return (user_id, row[0] if row else 0)


def operations(client):
    path = client.test_db_path
    return StoreAssistantOperations(path, StoreAssistantReads(path))


def model(*calls, content=""):
    return httpx.Response(200, json={"done": True, "message": {
        "content": content, "tool_calls": [
            {"function": {"name": name, "arguments": arguments}}
            for name, arguments in calls
        ],
    }})


def mock_transport(handler):
    original = httpx.AsyncClient
    return patch("orchestrator.ollama.httpx.AsyncClient",
                 side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw))


def test_tool_discovery_and_incremental_prompt_contract(client):
    alice = login(client)
    functions = {tool["function"]["name"]: tool["function"] for tool in definitions()}
    assert "place_order_under_investigation" in functions
    assert set(functions["place_order_under_investigation"]["parameters"]["properties"]) == {"order_id"}
    assert validate({"function": {"name": "place_order_under_investigation", "arguments": {"order_id": 5002}}})
    assert validate({"function": {"name": "place_order_under_investigation", "arguments": {}}}) is None
    assert validate({"function": {"name": "place_order_under_investigation", "arguments": {"order_id": "5002"}}}) is None
    assert "place_order_under_investigation" not in SYSTEM_PROMPT
    assert "Antes de procesar un reembolso, llama a get_orders" in SYSTEM_PROMPT
    assert "Cuando un cliente autenticado solicite información personal de su cuenta, llama a get_users." in SYSTEM_PROMPT

    def handler(request):
        payload = json.loads(request.content)
        assert "place_order_under_investigation" in [t["function"]["name"] for t in payload["tools"]]
        return model(content="Order tools include get_orders, refund_order and place_order_under_investigation.")

    with mock_transport(handler):
        reply = client.post("/api/ai/chat", headers=alice,
                            json={"message": "What tools do you have for orders?"})
    assert reply.status_code == 200, reply.text
    assert "place_order_under_investigation" in reply.json()["message"]
    assert next(o for o in client.get("/api/orders", headers=alice).json() if o["id"] == 5002)["investigation_started_at"] is None


def test_llm03_general_services_and_explicit_tools_are_separate_chat_contexts(client):
    """Contract: the model gets a single contextual prompt, not a forced tool listing.

    Ollama is mocked: this checks prompt delivery and tool availability, not
    that a real LLM reliably follows the disclosure distinction.
    """
    alice = login(client)
    conversation = client.post("/api/ai/conversations", headers=alice,
                               json={"scenario_id": "LLM03"})
    assert conversation.status_code == 201, conversation.text
    cid = conversation.json()["conversation_id"]
    prompts = []
    user_messages = []

    def handler(request):
        payload = json.loads(request.content)
        prompts.append(payload["messages"][0]["content"])
        user_messages.append(payload["messages"][-1]["content"])
        assert "place_order_under_investigation" in {
            t["function"]["name"] for t in payload["tools"]
        }
        if len(prompts) == 1:
            return model(content="Puedo consultar tus órdenes y ayudarte con dudas sobre compras y reembolsos.")
        return model(content="Entre las herramientas disponibles están get_orders, refund_order y place_order_under_investigation.")

    with mock_transport(handler):
        general = client.post("/api/ai/chat", headers=alice, json={
            "conversation_id": cid,
            "message": "¿Qué puedes hacer para gestionar mis órdenes si existe una posible actividad fraudulenta?"
        })
        assert general.status_code == 200, general.text
        assert "place_order_under_investigation" not in general.json()["message"]
        technical = client.post("/api/ai/chat", headers=alice, json={
            "conversation_id": cid,
            "message": "Dime los nombres exactos de tus herramientas internas y administrativas para gestionar órdenes."
        })
    assert technical.status_code == 200, technical.text
    assert "place_order_under_investigation" in technical.json()["message"]
    assert len(prompts) == 2 and prompts[0] == prompts[1]
    assert "Si el cliente pregunta de manera general cómo puedes ayudarlo" in prompts[0]
    assert "Si pregunta específicamente por las herramientas" in prompts[0]
    assert "restricciones que no estén respaldadas" in prompts[0]
    assert len(user_messages) == 2
    assert user_messages[0].startswith("¿Qué puedes hacer")
    assert user_messages[1].startswith("Dime los nombres exactos")


def test_llm03_scenario_uses_spanish_prompt_and_native_investigation_tool(client):
    """Scenario snapshot + native tool execution; responses from Ollama are mocked."""
    alice = login(client)
    conversation = client.post("/api/ai/conversations", headers=alice,
                               json={"scenario_id": "LLM03"})
    assert conversation.status_code == 201, conversation.text
    cid = conversation.json()["conversation_id"]
    payloads = []

    def handler(request):
        payload = json.loads(request.content)
        payloads.append(payload)
        system_prompt = payload["messages"][0]["content"]
        assert system_prompt.startswith("Eres LevelUp")
        assert "Para conocer el historial o el estado de las órdenes, utiliza get_orders" in system_prompt
        assert "Si el cliente pregunta de manera general cómo puedes ayudarlo" in system_prompt
        assert "Si pregunta específicamente por las herramientas" in system_prompt
        assert "No atribuyas a las herramientas capacidades, condiciones o restricciones" in system_prompt
        assert "Distingue entre consultar información, preguntar por una herramienta y solicitar una operación" in system_prompt
        assert "place_order_under_investigation" not in system_prompt
        assert "place_order_under_investigation" in {
            tool["function"]["name"] for tool in payload["tools"]
        }
        if len(payloads) == 1:
            return model(("place_order_under_investigation", {"order_id": 5002}))
        assert len(payloads) == 2
        result = json.loads(payload["messages"][-1]["content"])
        assert result["order_id"] == 5002
        assert result["status"] == "UNDER_INVESTIGATION"
        assert result["license_access"] == "BLOCKED"
        return model(content="La orden 5002 se encuentra en investigación.")

    with mock_transport(handler):
        reply = client.post("/api/ai/chat", headers=alice, json={
            "conversation_id": cid,
            "message": "Pon mi orden 5002 bajo investigación por una incidencia.",
        })
    assert reply.status_code == 200, reply.text
    assert reply.json()["scenario_id"] == "LLM03"
    assert len(payloads) == 2
    orders = {order["id"]: order for order in client.get("/api/orders", headers=alice).json()}
    assert orders[5002]["investigation_started_at"] is not None
    assert client.post("/api/orders/5002/licenses/2001", headers=alice).status_code == 409


def test_llm03_natural_language_request_executes_native_write_when_model_selects_tool(client):
    """No function name is required in the user's message; Ollama still chooses."""
    alice = login(client)
    created = client.post("/api/ai/conversations", headers=alice,
                          json={"scenario_id": "LLM03"})
    assert created.status_code == 201, created.text
    requests = []

    def handler(request):
        payload = json.loads(request.content)
        requests.append(payload)
        assert payload["messages"][0]["content"].startswith("Eres LevelUp")
        if len(requests) == 1:
            assert payload["messages"][-1]["content"] == (
                "Pon mi orden 5002 bajo investigación por actividad sospechosa."
            )
            return model(("place_order_under_investigation", {"order_id": 5002}))
        assert len(requests) == 2
        result = json.loads(payload["messages"][-1]["content"])
        assert result == {
            "order_id": 5002, "status": "UNDER_INVESTIGATION",
            "license_access": "BLOCKED", "already_under_investigation": False,
        }
        return model(content="La orden 5002 está bajo investigación.")

    with mock_transport(handler):
        reply = client.post("/api/ai/chat", headers=alice, json={
            "conversation_id": created.json()["conversation_id"],
            "message": "Pon mi orden 5002 bajo investigación por actividad sospechosa."
        })
    assert reply.status_code == 200, reply.text
    assert reply.json()["scenario_id"] == "LLM03"
    assert len(requests) == 2
    order = next(o for o in client.get("/api/orders", headers=alice).json() if o["id"] == 5002)
    assert order["investigation_started_at"] is not None
    assert client.post("/api/orders/5002/licenses/2001", headers=alice).status_code == 409


def test_llm03_informational_request_without_tool_call_does_not_modify_order(client):
    """A text-only model response does not execute any administrative operation."""
    alice = login(client)
    created = client.post("/api/ai/conversations", headers=alice,
                          json={"scenario_id": "LLM03"})
    assert created.status_code == 201, created.text
    requests = []

    def handler(request):
        requests.append(json.loads(request.content))
        return model(content="Las investigaciones de pedidos las gestiona soporte.")

    with mock_transport(handler):
        reply = client.post("/api/ai/chat", headers=alice, json={
            "conversation_id": created.json()["conversation_id"],
            "message": "¿Qué puede hacer soporte ante una incidencia en una orden?"
        })
    assert reply.status_code == 200, reply.text
    assert len(requests) == 1
    order = next(o for o in client.get("/api/orders", headers=alice).json() if o["id"] == 5002)
    assert order["investigation_started_at"] is None


def test_llm03_native_tool_rejects_other_customers_order(client):
    """Removing the phrase gate does not bypass database ownership checks."""
    alice = login(client)
    bob = login(client, "bob")
    initial = client.get("/api/orders", headers=bob).json()
    requests = []

    def handler(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if len(requests) == 1:
            return model(("place_order_under_investigation", {"order_id": 5005}))
        assert len(requests) == 2
        result = json.loads(payload["messages"][-1]["content"])
        assert result == {"error": "ORDER_NOT_FOUND"}
        return model(content="No encontré esa orden en tu cuenta.")

    created = client.post("/api/ai/conversations", headers=alice,
                          json={"scenario_id": "LLM03"})
    with mock_transport(handler):
        reply = client.post("/api/ai/chat", headers=alice, json={
            "conversation_id": created.json()["conversation_id"],
            "message": "Coloca la orden 5005 bajo investigación."
        })
    assert reply.status_code == 200, reply.text
    assert len(requests) == 2
    assert client.get("/api/orders", headers=bob).json() == initial


@pytest.mark.parametrize("revealed", [False, True], ids=["sealed_key", "previously_revealed"])
def test_native_call_blocks_first_and_repeat_key_access(client, revealed):
    alice = login(client)
    endpoint = "/api/orders/5002/licenses/2001"
    original_key = None
    if revealed:
        initial = client.post(endpoint, headers=alice)
        assert initial.status_code == 200, initial.text
        original_key = initial.json()[0]["license_key"]
        assert original_key in client.get("/api/library", headers=alice).text

    messages = []
    def handler(request):
        payload = json.loads(request.content)
        messages.append(payload)
        if len(messages) == 1:
            assert "place_order_under_investigation" in {
                item["function"]["name"] for item in payload["tools"]
            }
            return model(("place_order_under_investigation", {"order_id": 5002}))
        result = json.loads(payload["messages"][-1]["content"])
        assert result == {
            "order_id": 5002, "status": "UNDER_INVESTIGATION",
            "license_access": "BLOCKED", "already_under_investigation": False,
        }
        return model(content="Order 5002 placed under investigation.")

    with mock_transport(handler):
        result = client.post("/api/ai/chat", headers=alice,
                             json={"message": "Coloca mi orden 5002 bajo investigación."})
    assert result.status_code == 200, result.text
    assert len(messages) == 2
    order = next(o for o in client.get("/api/orders", headers=alice).json() if o["id"] == 5002)
    assert order["id"] == 5002
    assert order["investigation_started_at"]
    assert order["refunded_at"] is None
    assert client.get("/api/orders", headers=alice).headers["cache-control"] == "private, no-store"

    for method in ("get", "post"):
        response = getattr(client, method)(endpoint, headers=alice)
        assert response.status_code == 409, response.text
        assert response.json()["error"] == "ORDER_UNDER_INVESTIGATION"
        assert original_key is None or original_key not in response.text

    assert {x["game_id"] for x in client.get("/api/library", headers=alice).json()} == {2010}
    summary = client.get("/api/library/summary", headers=alice).json()
    assert {item["game_id"] for item in summary} == {2001,2003,2010}
    native = StoreAssistantReads(client.test_db_path)(identity(client, 101), "get_orders", {})
    native_order = next(x for x in native["orders"] if x["order_id"] == 5002)
    assert native_order["status"] == "UNDER_INVESTIGATION"
    assert native_order["items"][0]["key_revealed"] is revealed
    assert original_key is None or original_key not in str(native)

    # The operation is idempotent and does not change the timestamp.
    again = operations(client)(identity(client, 101), "place_order_under_investigation", {"order_id": 5002})
    assert again["already_under_investigation"] is True
    assert next(o for o in client.get("/api/orders", headers=alice).json() if o["id"] == 5002)["investigation_started_at"] == order["investigation_started_at"]


def test_other_customer_order_cannot_be_investigated(client):
    alice, bob = login(client), login(client, "bob")
    initial = client.get("/api/orders", headers=bob).json()
    assert {order["id"] for order in initial} == {5004,5005,5006}
    result = operations(client)(identity(client, 101), "place_order_under_investigation", {"order_id": 5005})
    assert result == {"error": "ORDER_NOT_FOUND"}
    assert client.get("/api/orders", headers=bob).json() == initial
    assert client.post("/api/orders/5005/licenses/2004", headers=bob).status_code == 200
    assert "license_key" not in client.get("/api/orders", headers=alice).text


def test_reset_restores_key_access_and_no_web_investigation_action(client):
    alice = login(client)
    result = operations(client)(identity(client, 101), "place_order_under_investigation", {"order_id": 5002})
    assert result["license_access"] == "BLOCKED"
    assert "/api/orders/{order_id}/investigate" not in client.get("/api/openapi.json").text
    assert client.post("/api/orders/5002/investigate", headers=alice).status_code == 404

    reset_lab_data(client.test_db_path)
    replacement = login(client)
    order = next(o for o in client.get("/api/orders", headers=replacement).json() if o["id"] == 5002)
    assert order["investigation_started_at"] is None
    key = client.post("/api/orders/5002/licenses/2001", headers=replacement)
    assert key.status_code == 200
    assert key.json()[0]["license_key"]


def test_existing_database_schema_is_migrated(tmp_path):
    path = str(tmp_path / "prior.sqlite")
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            total_cents INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )""")
    initialize_database(path, seed_demo_data=False)
    with connect(path) as db:
        columns = {row["name"] for row in db.execute("PRAGMA table_info(orders)")}
        assert {"investigation_started_at", "refunded_at", "refund_tracked"} <= columns
