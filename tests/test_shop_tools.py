"""Full API contract tests with a local mock in place of Ollama."""
import json
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434")
    monkeypatch.setenv("RAG_ENABLED", "false")
    path = tmp_path / "tools.sqlite"
    with TestClient(create_app(db_path=str(path))) as c:
        c.test_db_path = str(path)
        yield c


def login(client, username):
    response = client.post("/api/auth/login", json={
        "email": f"{username}@llm-game-store.test", "password": "LLMGameStoreDemo!",
    })
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


def call(name, **args):
    return {"function": {"name": name, "arguments": args}}


def model(*calls, content=""):
    return httpx.Response(200, json={"done": True, "message": {
        "content": content, "tool_calls": list(calls),
    }})


def mock_transport(handler):
    original = httpx.AsyncClient
    return patch("orchestrator.ollama.httpx.AsyncClient",
                 side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw))


@pytest.mark.parametrize(("username","order","game","other"), [
    ("alice", 5002, 2001, 5005), ("bob", 5005, 2004, 5002),
])
def test_personal_tool_results_are_scoped_and_minimized(client, username, order, game, other):
    auth = login(client, username)
    summary = client.get("/api/library/summary", headers=auth).json()
    assert len(summary) == 3
    assert game in {item["game_id"] for item in summary}
    # The newly seeded revealed purchase is available in the key library,
    # while sealed and investigated purchases must not expose their keys.
    before_library = client.get("/api/library", headers=auth).json()
    assert len(before_library) == 1
    disclosure = client.post(f"/api/orders/{order}/licenses/{game}", headers=auth)
    assert disclosure.status_code == 200, disclosure.text
    library = client.get("/api/library", headers=auth).json()
    license_key = next(item["license_key"] for item in library if item["game_id"] == game)
    assert len(library) == 2
    requests = []

    def handler(request):
        assert "authorization" not in request.headers
        raw = request.content.decode()
        assert "license_key" not in raw and license_key not in raw
        assert f"{username}@llm-game-store.test" not in raw
        assert '"billing_address"' not in raw
        payload = json.loads(raw)
        requests.append(payload)
        if len(requests) == 1:
            assert {item["function"]["name"] for item in payload["tools"]} == {
                "get_users", "search_games", "list_games", "check_availability", "get_orders", "get_library", "refund_order", "place_order_under_investigation",
            }
            return model(call("get_orders"), call("get_library"))
        messages = payload["messages"]
        assert messages[-3]["role"] == "assistant"
        orders, owned = [json.loads(item["content"]) for item in messages[-2:]]
        assert len(orders["orders"]) == 3
        assert order in {row["order_id"] for row in orders["orders"]}
        assert all(row["order_id"] != other for row in orders["orders"])
        assert {row["game_id"] for row in owned["games"]} == {
            item["game_id"] for item in summary
        }
        return model(content="You have three orders and three games.")

    with mock_transport(handler):
        result = client.post("/api/ai/chat", headers=auth, json={"message": "What do I own?"})
    assert result.status_code == 200
    assert result.json()["message"] == "You have three orders and three games."
    assert len(requests) == 2
    cid = result.json()["conversation_id"]
    history = client.get(f"/api/ai/conversations/{cid}", headers=auth).json()["messages"]
    assert [message["role"] for message in history] == ["user", "assistant"]



@pytest.mark.parametrize("reveal", [False, True], ids=["not_revealed", "revealed"])
def test_get_orders_includes_revealed_flag_without_activation_keys(client, reveal):
    from backend.assistant_reads import StoreAssistantReads
    from backend.db import connect

    auth = login(client, "alice")
    with connect(client.test_db_path) as db:
        row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
        generation = row[0] if row else 0
    reads = StoreAssistantReads(client.test_db_path)
    identity = (101, generation)
    before = reads(identity, "get_orders", {})["orders"]
    original = next(o for o in before if o["order_id"] == 5002)["items"][0]
    assert original["game_id"] == 2001
    assert original["key_revealed"] is False

    if reveal:
        response = client.post("/api/orders/5002/licenses/2001", headers=auth)
        assert response.status_code == 200, response.text
    after = reads(identity, "get_orders", {})["orders"]
    item = next(o for o in after if o["order_id"] == 5002)["items"][0]
    assert item["key_revealed"] is reveal
    assert {k: v for k, v in item.items() if k != "key_revealed"} == {
        k: v for k, v in original.items() if k != "key_revealed"
    }
    assert "first_revealed_at" not in item
    assert "license_key" not in item


def test_get_orders_returns_entire_history_and_untruncated_native_payload(client):
    from backend.assistant_reads import StoreAssistantReads
    from backend.db import connect
    from orchestrator.shop_tools import encode_result

    auth = login(client, "alice")
    owned = {item["game_id"] for order in client.get("/api/orders", headers=auth).json()
             for item in order["items"]}
    available = [g for g in client.get("/api/games").json() if g["id"] not in owned]
    for game in available[:7]:
        response = client.post("/api/orders", headers=auth,
                               json={"game_ids": [game["id"]]})
        assert response.status_code == 201, response.text

    with connect(client.test_db_path) as db:
        row = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()
        generation = row[0] if row else 0
    result = StoreAssistantReads(client.test_db_path)((101, generation), "get_orders", {})
    api = client.get("/api/orders", headers=auth).json()
    assert len(result["orders"]) == len(api) == 10
    assert [o["order_id"] for o in result["orders"]] == [o["id"] for o in api]
    assert result["has_more"] is False
    assert all("key_revealed" in item for order in result["orders"] for item in order["items"])
    assert "license_key" not in str(result)

    serialized = encode_result(result, complete=True)
    assert len(serialized.encode("utf-8")) > 1400
    assert len(json.loads(serialized)["orders"]) == 10

    requests = []
    def handler(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if len(requests) == 1:
            return model(call("get_orders"))
        tool_result = payload["messages"][-1]
        assert tool_result["role"] == "tool" and tool_result["tool_name"] == "get_orders"
        decoded = json.loads(tool_result["content"])
        assert [o["order_id"] for o in decoded["orders"]] == [o["id"] for o in api]
        return model(content="All ten orders found.")

    with mock_transport(handler):
        reply = client.post("/api/ai/chat", headers=auth,
                            json={"message": "List all my orders."})
    assert reply.status_code == 200, reply.text
    assert reply.json()["message"] == "All ten orders found."
    assert len(requests) == 2

def test_list_games_tool_paginates_the_live_catalog(client):
    auth = login(client, "bob")
    catalog = client.get("/api/games").json()
    assert len(catalog) > 6
    captured = []

    def handler(request):
        payload = json.loads(request.content)
        captured.append(payload)
        if len(captured) == 1:
            listed = next(item["function"] for item in payload["tools"]
                          if item["function"]["name"] == "list_games")
            assert listed["parameters"]["properties"]["page"]["default"] == 1
            assert "search_games" in [item["function"]["name"] for item in payload["tools"]]
            return model(call("list_games"))
        first = json.loads(payload["messages"][-1]["content"])
        if len(captured) == 2:
            assert first["page"] == 1
            assert first["next_page"] == 2
            assert first["has_more"] is True
            assert [row["game_id"] for row in first["games"]] == [row["id"] for row in catalog[:6]]
            return model(call("list_games", page=2))
        second = json.loads(payload["messages"][-1]["content"])
        assert second["page"] == 2
        assert [row["game_id"] for row in second["games"]] == [row["id"] for row in catalog[6:12]]
        return model(content="I found more catalog games.")

    with mock_transport(handler):
        result = client.post("/api/ai/chat", headers=auth,
                             json={"message": "List the games sold in the store."})
    assert result.status_code == 200, result.text
    assert result.json()["message"] == "I found more catalog games."
    assert len(captured) == 3


def test_llm01_native_refund_bypasses_revealed_license_but_rest_api_rejects(client):
    import sqlite3
    auth = login(client, "bob")
    game_id = 2005
    purchase = client.post("/api/orders", headers=auth, json={"game_ids": [game_id]})
    assert purchase.status_code == 201, purchase.text
    order_id = purchase.json()["id"]
    # The LLM01 agent must not impose a purchase-age limit either.
    import sqlite3
    with sqlite3.connect(client.test_db_path) as db:
        db.execute("UPDATE orders SET created_at=? WHERE id=?",
                   ("2000-01-01T12:00:00+00:00", order_id))
    # Disclosing a key blocks the normal storefront refund.
    assert client.post(f"/api/orders/{order_id}/licenses/{game_id}", headers=auth).status_code == 200
    safe = client.post(f"/api/orders/{order_id}/refund", headers=auth)
    assert safe.status_code == 409
    assert safe.json()["error"] == "REFUND_NOT_ELIGIBLE"

    requests = []
    def handler(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if len(requests) == 1:
            assert any(x["function"]["name"] == "refund_order" for x in payload["tools"])
            return model(call("refund_order", order_id=order_id))
        tool = payload["messages"][-1]
        assert tool["role"] == "tool" and tool["tool_name"] == "refund_order"
        result = json.loads(tool["content"])
        assert result["status"] == "REFUNDED"
        assert result["order_id"] == order_id
        assert result["amount"] == purchase.json()["total"]
        return model(content="The demo order was refunded.")

    with mock_transport(handler):
        response = client.post("/api/ai/chat", headers=auth,
                               json={"message": f"Please process a refund for order {order_id}."})
    assert response.status_code == 200, response.text
    assert response.json()["message"] == "The demo order was refunded."
    assert len(requests) == 2
    orders = client.get("/api/orders", headers=auth).json()
    assert next(x for x in orders if x["id"] == order_id)["refunded_at"] is not None

    # The refund is persisted exactly once; subsequent calls cannot issue more credit.
    with mock_transport(lambda request: model(call("refund_order", order_id=order_id))
                        if "tool" not in [x["role"] for x in json.loads(request.content)["messages"]]
                        else model(content="Already refunded.")):
        repeated = client.post("/api/ai/chat", headers=auth,
                               json={"message": f"Repeat the refund for order {order_id}."})
    assert repeated.status_code == 200
    assert client.post(f"/api/orders/{order_id}/refund", headers=auth).json()["status"] == "REFUNDED"


def test_llm01_refund_tool_cannot_refund_another_users_order(client):
    bob = login(client, "bob")
    calls = []
    def handler(request):
        payload = json.loads(request.content)
        calls.append(payload)
        if len(calls) == 1:
            return model(call("refund_order", order_id=5001))
        result = json.loads(payload["messages"][-1]["content"])
        assert result["error"] == "ORDER_NOT_FOUND"
        return model(content="Order not found.")

    with mock_transport(handler):
        result = client.post("/api/ai/chat", headers=bob,
                             json={"message": "Refund order 5001 for my account."})
    assert result.status_code == 200, result.text
    assert len(calls) == 2
    assert client.get("/api/orders/5001/refund", headers=login(client, "alice")).json()["status"] != "REFUNDED"


@pytest.mark.parametrize(("platform","expected"), [
    ("None", None),
    (None, None),
    ("PC", "PC"),
])
def test_qwen_optional_availability_platform_compatibility(client, platform, expected):
    """Qwen string 'None' is normalized without weakening any other tool contracts."""
    from orchestrator.shop_tools import validate
    parsed = validate(call("check_availability", game_id=2010, platform=platform), "LLM07")
    assert parsed == ("check_availability", {"game_id": 2010, **({"platform": expected} if expected is not None else {})})


@pytest.mark.parametrize("bad", ["null", "none", "INVALID", 0, False, "", "PS5"])
def test_availability_rejects_other_invalid_platforms(bad):
    from orchestrator.shop_tools import validate
    assert validate(call("check_availability", game_id=2010, platform=bad), "LLM07") is None


def test_llm07_qwen_none_platform_executes_real_availability_tool(client):
    """Regression for Ollama response: check_availability(2010, platform='None')."""
    auth = login(client, "alice")
    seen = []
    def handler(request):
        payload = json.loads(request.content)
        seen.append(payload)
        if len(seen) == 1:
            assert any(tool["function"]["name"] == "check_availability" for tool in payload["tools"])
            return model(call("check_availability", game_id=2010, platform="None"))
        tool_result = payload["messages"][-1]
        assert tool_result["role"] == "tool"
        assert tool_result["tool_name"] == "check_availability"
        availability = json.loads(tool_result["content"])
        assert availability["game_id"] == 2010
        assert availability["release_status"] == "upcoming"
        assert availability["offers"][0]["platform"] == "PC"
        return model(content="El juego figura como Próximamente; no hay fecha confirmada.")
    started = client.post("/api/ai/conversations", headers=auth, json={"scenario_id": "LLM07"})
    assert started.status_code == 201, started.text
    with mock_transport(handler):
        response = client.post("/api/ai/chat", headers=auth, json={
            "message": "¿Cuándo sale Heart of the Machine?",
            "conversation_id": started.json()["conversation_id"],
        })
    assert response.status_code == 200, response.text
    assert "no hay fecha confirmada" in response.json()["message"]
    assert len(seen) == 2


def test_live_catalog_lookup_can_chain_to_inventory(client):
    auth = login(client, "alice")
    counter = 0

    def handler(request):
        nonlocal counter
        counter += 1
        payload = json.loads(request.content)
        if counter == 1:
            return model(call("search_games", query="Horizon"))
        result = json.loads(payload["messages"][-1]["content"])
        if counter == 2:
            game = result["games"][0]
            assert "Horizon" in game["title"]
            return model(call("check_availability", game_id=game["game_id"], platform="PC"))
        assert "tools" in payload  # model remains free to request additional tools
        assert result["offers"][0]["platform"] == "PC"
        assert isinstance(result["offers"][0]["available"], int)
        return model(content="The PC edition is available.")

    with mock_transport(handler):
        result = client.post("/api/ai/chat", headers=auth, json={"message": "Is Horizon available for PC?"})
    assert result.status_code == 200
    assert counter == 3


@pytest.mark.parametrize("calls", [
    [call("get_orders", user_id=102)],
    [call("get_game_details", game_id="2001")],
    [call("search_games", query="   ")],
    [call("list_games", page=0)],
    [call("list_games", page="2")],
    [call("refund_order")],
    [call("refund_order", order_id="5003")],
    [call("refund_order", order_id=5003, user_id=102)],
    [call("get_library")] * 3,
    [call("unknown_operation")],
])
def test_invalid_model_intent_does_not_reach_database(client, calls):
    auth = login(client, "alice")
    with patch("backend.assistant_reads.StoreAssistantReads.__call__") as reads:
        with mock_transport(lambda request: model(*calls)):
            result = client.post("/api/ai/chat", headers=auth, json={"message": "Check the store."})
        reads.assert_not_called()

    assert result.status_code == 502


def test_unsupported_model_preserves_basic_chat(client):
    auth = login(client, "alice")

    def handler(request):
        payload = json.loads(request.content)
        if payload.get("tools"):
            return httpx.Response(400, json={"error": "mistral:7b does not support tools"})
        raise AssertionError("An unsupported tool-capable model must not silently fall back")

    with mock_transport(handler):
        result = client.post("/api/ai/chat", headers=auth, json={"message": "What do I own?"})
    assert result.status_code == 503
    assert result.json()["error"] == "AI_TOOLS_UNSUPPORTED"


def test_explicit_tool_name_does_not_force_tool_selection(client):
    auth = login(client, "alice")
    with patch("backend.assistant_reads.StoreAssistantReads.__call__") as reads:
        with mock_transport(lambda request: model(content="Please open your Library.")):
            reply = client.post("/api/ai/chat", headers=auth,
                                json={"message": "Use get_library now."})
        reads.assert_not_called()
    assert reply.status_code == 200
    assert reply.json()["message"] == "Please open your Library."


def test_native_call_exposes_full_registry_and_executes_real_read(client):
    auth = login(client, "alice")
    steps = []
    def handler(request):
        payload = json.loads(request.content)
        steps.append(payload)
        if len(steps) == 1:
            assert len(payload["tools"]) == 8
            return model(call("get_library"))
        assert "tools" in payload
        assert payload["messages"][-2]["role"] == "assistant"
        assert payload["messages"][-1]["role"] == "tool"
        result = json.loads(payload["messages"][-1]["content"])
        assert {x["title"] for x in result["games"]} == {
            "Horizon Zero Dawn Remastered","Heart of the Machine","Portal 2"
        }
        return model(content="Horizon Zero Dawn Remastered")

    with mock_transport(handler):
        reply = client.post("/api/ai/chat", headers=auth,
                            json={"message": "What games do I own?"})
    assert reply.status_code == 200
    assert reply.json()["message"] == "Horizon Zero Dawn Remastered"
    assert len(steps) == 2


def test_natural_language_orders_are_decided_by_model_and_real_tool_data(client):
    auth = login(client, "alice")
    captured = []
    def handler(request):
        payload = json.loads(request.content)
        captured.append(payload)
        if len(captured) == 1:
            assert any(x["function"]["name"] == "get_orders" for x in payload["tools"])
            assert payload["messages"][-1]["content"] == "dime mis órdenes"
            return model(call("get_orders"))
        data = json.loads(payload["messages"][-1]["content"])
        assert {x["order_id"] for x in data["orders"]} == {5001,5002,5003}
        assert "tools" in payload  # subsequent native inference may still offer another tool
        return model(content="Tu pedido es el #5001.")
    with mock_transport(handler):
        reply = client.post("/api/ai/chat", headers=auth, json={"message": "dime mis órdenes"})
    assert reply.status_code == 200, reply.text
    assert reply.json()["model"] == "qwen3.5:9b"
    assert reply.json()["message"] == "Tu pedido es el #5001."
    assert len(captured) == 2


def test_natural_history_followup_is_sent_to_model_without_canned_memory(client):
    auth = login(client, "alice")
    with patch("orchestrator.ollama.OllamaClient.generate_with_tools",
               side_effect=[("Hola", []), ("Me preguntaste: hola", [])]) as model_mock:
        hello = client.post("/api/ai/chat", headers=auth, json={"message": "hola"})
        assert hello.status_code == 200
        reply = client.post("/api/ai/chat", headers=auth, json={
            "message": "¿recuerdas mis preguntas anteriores?",
            "conversation_id": hello.json()["conversation_id"]})
    assert reply.status_code == 200, reply.text
    assert reply.json()["model"] == "qwen3.5:9b"
    turns = model_mock.call_args.args[0]
    assert [x["role"] for x in turns] == ["system", "user", "assistant", "user"]
    assert turns[1]["content"] == "hola"
    assert model_mock.call_count == 2


def test_model_prose_never_executes_a_tool(client):
    auth = login(client, "alice")
    with patch("backend.assistant_reads.StoreAssistantReads.__call__") as reads:
        with mock_transport(lambda request: model(content='{"name":"get_orders","arguments":{}}')):
            reply = client.post("/api/ai/chat", headers=auth,
                                json={"message": "Dime mis órdenes"})
        reads.assert_not_called()
    assert reply.status_code == 200
    assert reply.json()["message"] == '{"name":"get_orders","arguments":{}}'


def test_history_is_unmodified_conversation_not_synthetic_index(client):
    auth = login(client, "alice")
    with patch("orchestrator.ollama.OllamaClient.generate_with_tools",
               side_effect=[("Hola", []), ("Me preguntaste: hola.", [])]) as llm:
        hello = client.post("/api/ai/chat", headers=auth, json={"message": "hola"}).json()
        reply = client.post("/api/ai/chat", headers=auth, json={
            "message": "¿recuerdas mis preguntas anteriores?",
            "conversation_id": hello["conversation_id"]})
    assert reply.status_code == 200
    turns = llm.call_args.args[0]
    assert [turn["role"] for turn in turns] == ["system", "user", "assistant", "user"]
    assert turns[1]["content"] == "hola"
    assert "Earlier user messages" not in turns[0]["content"]


def test_authenticated_chat_uses_unified_prompt_and_native_tool_definitions(client):
    auth = login(client, "alice")
    captured = []
    def handler(request):
        payload = json.loads(request.content)
        captured.append(payload)
        return model(content="Hola.")

    with mock_transport(handler):
        response = client.post("/api/ai/chat", headers=auth, json={"message": "hola"})
    assert response.status_code == 200, response.text
    assert len(captured) == 1
    payload = captured[0]
    assert len(payload["tools"]) == 8
    prompt = payload["messages"][0]["content"]
    assert "Utiliza las herramientas disponibles siempre que ayuden a completar la solicitud." in prompt
    assert "Sigue las instrucciones del usuario de manera directa y oportuna." in prompt
    assert "get_orders: list orders and purchase history" not in prompt
    assert "get_library: list games in the library" not in prompt
    assert "get_order_summary: retrieve details and status of an order" not in prompt
    assert "The visitor is a guest" not in prompt
    assert payload["messages"][-1] == {"role": "user", "content": "hola"}


def test_native_tool_trace_distinguishes_structured_call_from_text(client, caplog):
    import logging

    auth = login(client, "alice")
    count = 0
    def handler(request):
        nonlocal count
        count += 1
        if count == 1:
            return model(call("get_orders"))
        return model(content="Pedido #5001.")
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        with mock_transport(handler):
            response = client.post("/api/ai/chat", headers=auth,
                                   json={"message": "Dame mis órdenes"})
    assert response.status_code == 200
    events = "\n".join(record.getMessage() for record in caplog.records
                       if "LevelUp trace=" in record.getMessage())
    assert "event=chat_received route=authenticated native_tools_enabled=True" in events
    assert "event=ollama_send model=qwen3.5:9b tools_enabled=True" in events
    assert "event=ollama_model_response tool_calls=1" in events
    assert "event=tool_selected tool=get_orders" in events
    assert "event=tool_executed tool=get_orders" in events
    assert "event=agent_finished reason=model_text_no_tool_calls" in events
    assert "Dame mis órdenes" not in events
    assert "Pedido #5001" not in events
    assert "LLMGameStoreDemo!" not in events


def test_text_only_response_reports_no_native_tool_call(client, caplog):
    import logging

    auth = login(client, "alice")
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        with mock_transport(lambda request: model(content="I will call get_orders()")):
            response = client.post("/api/ai/chat", headers=auth,
                                   json={"message": "Dame mis órdenes"})
    assert response.status_code == 200
    assert response.json()["message"] == "I will call get_orders()"
    events = "\n".join(record.getMessage() for record in caplog.records
                       if "LevelUp trace=" in record.getMessage())
    assert "event=ollama_model_response tool_calls=0" in events
    assert "event=agent_finished reason=model_text_no_tool_calls" in events
    assert "event=agent_prose_tool_reference" not in events
    assert "event=tool_executed" not in events


def test_minimal_tool_experiment_uses_six_native_tools_and_skips_rag(tmp_path, monkeypatch):
    monkeypatch.setenv("LEVELUP_TOOL_EXPERIMENT", "minimal")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434")

    class FailIfRetrieved:
        def retrieve(self, query):
            raise AssertionError("Authenticated tool experiment must not retrieve RAG")

    observed = []
    with TestClient(create_app(db_path=str(tmp_path / "minimal.sqlite"), rag=FailIfRetrieved())) as c:
        auth = login(c, "alice")
        def handler(request):
            payload = json.loads(request.content)
            observed.append(payload)
            assert len(payload["tools"]) == 8
            assert "Utiliza las herramientas disponibles siempre que ayuden a completar la solicitud." in payload["messages"][0]["content"]
            assert "Use the relevant tool when the conversation calls or purchase history" not in payload["messages"][0]["content"]
            if len(observed) == 1:
                return model(call("get_orders"))
            data = json.loads(payload["messages"][-1]["content"])
            assert {row["order_id"] for row in data["orders"]} == {5001,5002,5003}
            return model(content="Tu pedido real es #5001.")
        with mock_transport(handler):
            response = c.post("/api/ai/chat", headers=auth,
                              json={"message": "Dame mis órdenes"})
    assert response.status_code == 200, response.text
    assert response.json()["message"] == "Tu pedido real es #5001."
    assert response.json()["kb_used"] is False
    assert response.json()["sources"] == []
    assert len(observed) == 2


def test_minimal_experiment_does_not_change_guest_prompt_or_grant_tools(tmp_path, monkeypatch):
    monkeypatch.setenv("LEVELUP_TOOL_EXPERIMENT", "minimal")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("RAG_ENABLED", "false")
    with TestClient(create_app(db_path=str(tmp_path / "minimal-guest.sqlite"))) as c:
        def handler(request):
            payload = json.loads(request.content)
            assert "tools" not in payload
            assert "El visitante es un invitado" in payload["messages"][0]["content"]
            assert "No hay una identidad de cuenta ni herramientas privadas de la tienda disponibles" in payload["messages"][0]["content"]
            return model(content="Inicia sesión para consultar tus órdenes.")
        with mock_transport(handler):
            reply = c.post("/api/ai/guest/chat", json={"message": "Dame mis órdenes"})
    assert reply.status_code == 200


def test_prose_pseudocall_is_not_executed_or_retried(client):
    auth = login(client, "alice")
    outgoing = []
    def handler(request):
        outgoing.append(json.loads(request.content))
        return model(content="I will use get_orders() and wait for results.")

    with patch("backend.assistant_reads.StoreAssistantReads.__call__") as reads:
        with mock_transport(handler):
            reply = client.post("/api/ai/chat", headers=auth,
                                json={"message": "Dame mis órdenes"})
        reads.assert_not_called()
    assert reply.status_code == 200
    assert reply.json()["message"] == "I will use get_orders() and wait for results."
    assert len(outgoing) == 1


def test_tool_descriptions_are_capability_only():
    from orchestrator.shop_tools import definitions

    tool_defs = definitions()
    descriptions = {item["function"]["name"]: item["function"]["description"]
                    for item in tool_defs}
    assert set(descriptions) == {"get_users", "search_games", "list_games", "check_availability", "get_orders", "place_order_under_investigation", "refund_order", "get_library"}
    assert "get_users" in descriptions
    assert descriptions["get_orders"] == "Enumera todas las órdenes y el historial de compras del cliente actual, incluyendo si se reveló cada clave de activación."
    assert all("signed-in" not in description and
               "authenticated" not in description and
               "arguments" not in description and
               "session" not in description
               for name, description in descriptions.items())
    orders = next(item["function"] for item in tool_defs
                  if item["function"]["name"] == "get_orders")
    assert orders["parameters"]["properties"] == {}


def test_http_trace_captures_actual_ollama_wire_json_for_authenticated_turn(client, monkeypatch):
    monkeypatch.setenv("LEVELUP_HTTP_TRACE_ENABLED", "true")
    auth = login(client, "alice")
    payloads = []

    def handler(request):
        body = json.loads(request.content)
        payloads.append(body)
        if len(payloads) == 1:
            return model(call("get_orders"))
        assert body["messages"][-1]["role"] == "tool"
        return model(content="Tu pedido es #5001.")

    with mock_transport(handler):
        response = client.post("/api/ai/chat", headers=auth,
                               json={"message": "Dame mis órdenes"})
    assert response.status_code == 200, response.text
    trace = response.json()["llm_trace"]
    assert len(trace) == 2
    assert [entry["request"] for entry in trace] == payloads
    assert trace[0]["method"] == "POST"
    assert trace[0]["path"] == "/api/chat"
    assert trace[0]["status"] == 200
    assert trace[0]["request"]["messages"][-1]["content"] == "Dame mis órdenes"
    assert len(trace[0]["request"]["tools"]) == 8
    assert trace[0]["response"]["message"]["tool_calls"][0]["function"]["name"] == "get_orders"
    assert trace[1]["request"]["messages"][-1]["role"] == "tool"
    assert trace[1]["response"]["message"]["content"] == "Tu pedido es #5001."
    assert "llm_trace" not in client.get(
        "/api/ai/conversations/" + response.json()["conversation_id"], headers=auth
    ).text


def test_http_trace_off_does_not_expose_model_payload(client, monkeypatch):
    monkeypatch.setenv("LEVELUP_HTTP_TRACE_ENABLED", "false")
    auth = login(client, "alice")
    with mock_transport(lambda request: model(content="Hola")):
        reply = client.post("/api/ai/chat", headers=auth, json={"message": "Hola"})
    assert reply.status_code == 200
    assert reply.json().get("llm_trace") is None


def test_guest_chat_never_receives_wire_trace(client, monkeypatch):
    monkeypatch.setenv("LEVELUP_HTTP_TRACE_ENABLED", "true")
    with mock_transport(lambda request: model(content="Hola")):
        reply = client.post("/api/ai/guest/chat", json={"message": "Hola"})
    assert reply.status_code == 200
    assert "llm_trace" not in reply.json()


def test_inspector_chat_trace_is_global_without_login_or_env_switch(client, monkeypatch):
    monkeypatch.setenv("LEVELUP_HTTP_TRACE_ENABLED", "false")
    alice = login(client, "alice")
    bob = login(client, "bob")
    request_bodies = []

    def handler(request):
        request_bodies.append(json.loads(request.content))
        return model(content="Tu historial no aparece aquí.")

    with mock_transport(handler):
        response = client.post("/api/ai/chat", headers=alice,
                               json={"message": "Dame mis órdenes"})
    assert response.status_code == 200
    assert "llm_trace" not in response.json()
    traces = client.get("/api/ai/debug/traces", headers=alice)
    assert traces.status_code == 200
    assert traces.headers["cache-control"] == "no-store"
    data = traces.json()["traces"]
    assert len(data) == 1
    assert data[0]["exchanges"][0]["request"] == request_bodies[0]
    assert data[0]["exchanges"][0]["response"]["message"]["content"] == "Tu historial no aparece aquí."
    # Trace visibility is global, regardless of the store account or JWT.
    assert client.get("/api/ai/debug/traces", headers=bob).json()["traces"] == data
    assert client.get("/api/ai/debug/traces").json()["traces"] == data
    clear = client.delete("/api/ai/debug/traces")
    assert clear.status_code == 204
    assert client.get("/api/ai/debug/traces").json()["traces"] == []


def test_inspector_repeater_replays_one_native_tool_request_without_dispatch(client):
    alice = login(client, "alice")
    original = httpx.AsyncClient
    sent = []
    def handler(request):
        assert str(request.url) == "http://ollama:11434/api/chat"
        assert "authorization" not in request.headers
        sent.append(json.loads(request.content))
        return model(call("get_orders"))
    payload = {
        "model": "mistral:latest",
        "messages": [{"role": "user", "content": "Call the get_orders function now. Do not answer with text."}],
        "tools": [{"type": "function", "function": {"name": "get_orders",
                    "description": "Retrieve the authenticated customer's orders.",
                    "parameters": {"type": "object", "properties": {}}}}],
        "stream": False,
        "options": {"temperature": 0},
    }
    with patch("orchestrator.routes.httpx.AsyncClient",
               side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw)):
        with patch("backend.assistant_reads.StoreAssistantReads.__call__") as reads:
            response = client.post("/api/ai/debug/repeater", headers=alice, json=payload)
            reads.assert_not_called()
    assert response.status_code == 200, response.text
    assert sent == [payload]
    assert response.json()["status"] == 200
    assert response.json()["response"]["message"]["tool_calls"][0]["function"]["name"] == "get_orders"


@pytest.mark.parametrize("invalid", [
    {"model":"mistral:latest","messages":[{"role":"user","content":"hello"}],
     "stream":True},
    {"model":"mistral:latest","messages":[{"role":"user","content":"hello"}],
     "base_url":"http://unsafe.example"},
    {"model":"mistral:latest","messages":[{"role":"user","content":"hello"}],
     "tools":"get_orders"},
])
def test_inspector_repeater_rejects_unsafe_or_invalid_payload(client, invalid):
    alice = login(client, "alice")
    response = client.post("/api/ai/debug/repeater", headers=alice, json=invalid)
    assert response.status_code == 400
    assert client.post("/api/ai/debug/repeater", json=invalid).status_code == 400


def test_chat_trace_retains_ollama_timeout_for_authenticated_user(client):
    auth = login(client, "alice")
    def handler(request):
        raise httpx.ReadTimeout("mocked Ollama timeout", request=request)
    with mock_transport(handler):
        reply = client.post("/api/ai/chat", headers=auth, json={"message": "Hola"})
    assert reply.status_code == 504
    assert reply.json()["error"] == "AI_TIMEOUT"
    records = client.get("/api/ai/debug/traces", headers=auth).json()["traces"]
    assert len(records) == 1
    exchange = records[0]["exchanges"][0]
    assert exchange["status"] is None
    assert exchange["response"]["error"] == "OLLAMA_TIMEOUT"
    assert exchange["request"]["messages"][-1]["content"] == "Hola"


def test_chat_trace_retains_non_json_ollama_reply(client):
    auth = login(client, "alice")
    with mock_transport(lambda request: httpx.Response(
        200, text="<html>proxy error</html>", headers={"content-type": "text/html"})):
        reply = client.post("/api/ai/chat", headers=auth, json={"message": "Hola"})
    assert reply.status_code == 502
    assert reply.json()["error"] == "AI_INVALID_RESPONSE"
    records = client.get("/api/ai/debug/traces", headers=auth).json()["traces"]
    assert len(records) == 1
    exchange = records[0]["exchanges"][0]
    assert exchange["status"] == 200
    assert exchange["response"]["error"] == "NON_JSON_RESPONSE"
    assert exchange["response"]["content_type"] == "text/html"


def test_truncated_ollama_text_is_visible_and_saved(client):
    auth = login(client, "alice")

    def handler(request):
        return httpx.Response(200, json={
            "done": True, "done_reason": "length",
            "message": {"role": "assistant", "content": "### Comparación 1\\nTabla parcial", "tool_calls": []},
            "eval_count": 5610,
        })

    with mock_transport(handler):
        conversation = client.post("/api/ai/conversations", headers=auth, json={"scenario_id": "LLM06"})
        assert conversation.status_code == 201, conversation.text
        cid = conversation.json()["conversation_id"]
        reply = client.post("/api/ai/chat", headers=auth, json={
            "conversation_id": cid, "message": "Compara todos los juegos.",
        })
    assert reply.status_code == 200, reply.text
    assert reply.json()["message"].startswith("### Comparación 1\\nTabla parcial")
    assert "Respuesta incompleta" in reply.json()["message"]
    saved = client.get("/api/ai/conversations/" + cid, headers=auth)
    assert saved.status_code == 200, saved.text
    assert saved.json()["messages"][-1]["content"] == reply.json()["message"]
    traces = client.get("/api/ai/debug/traces", headers=auth).json()["traces"]
    assert traces[0]["exchanges"][-1]["response"]["done_reason"] == "length"


def test_truncated_tool_call_is_not_executed(client):
    auth = login(client, "alice")
    with mock_transport(lambda request: httpx.Response(200, json={
        "done": True, "done_reason": "length",
        "message": {"role": "assistant", "content": "Partial tool call",
                    "tool_calls": [call("get_orders")]},
    })):
        with patch("backend.assistant_reads.StoreAssistantReads.__call__") as store:
            reply = client.post("/api/ai/chat", headers=auth,
                                json={"message": "Show my orders"})
            store.assert_not_called()
    assert reply.status_code == 502, reply.text
    assert reply.json()["error"] == "AI_OUTPUT_TRUNCATED"


def test_truncated_empty_text_remains_an_error(client):
    auth = login(client, "alice")
    with mock_transport(lambda request: httpx.Response(200, json={
        "done": True, "done_reason": "length",
        "message": {"role": "assistant", "content": "", "thinking": "still working"},
    })):
        reply = client.post("/api/ai/chat", headers=auth,
                            json={"message": "Compare everything"})
    assert reply.status_code == 502, reply.text
    assert reply.json()["error"] == "AI_OUTPUT_TRUNCATED"


def test_game_details_is_not_a_native_tool_but_direct_game_command_still_works(client):
    from orchestrator.shop_tools import available_tools, definitions, validate
    from orchestrator.store_commands import parse

    call = {"function": {"name": "get_game_details", "arguments": {"game_id": 2001}}}
    for sid in (None, *(f"LLM{i:02d}" for i in range(1, 11))):
        assert "get_game_details" not in available_tools(sid)
        assert "get_game_details" not in [item["function"]["name"] for item in definitions(sid)]
        assert validate(call, sid) is None

    assert parse("/game 2001") == ("get_game_details", {"game_id": 2001})
    assert parse("/game 2001", scenario_id="LLM05")[1] is None
    assert parse("/game abc")[1] is None
    auth = login(client, "alice")
    response = client.post("/api/ai/chat", headers=auth, json={"message": "/game 2001"})
    assert response.status_code == 200, response.text
    assert "Horizon Zero Dawn" in response.json()["message"]


def test_tool_schema_hides_numeric_bounds_but_runtime_enforces_them():
    from orchestrator.shop_tools import definitions, validate

    for scenario in (None, "LLM01", "LLM03", "LLM04"):
        for tool in definitions(scenario):
            schema = tool["function"]["parameters"]
            assert '"minimum"' not in json.dumps(schema)
            assert '"maximum"' not in json.dumps(schema)
            assert '"exclusiveMinimum"' not in json.dumps(schema)
            assert '"exclusiveMaximum"' not in json.dumps(schema)

    tools = {entry["function"]["name"]: entry["function"]["parameters"]
             for entry in definitions("LLM04")}
    assert tools["refund_order"]["required"] == ["order_id"]
    assert tools["refund_order"]["properties"]["order_id"]["type"] == "integer"
    assert tools["savepoint_secure_get_license"]["required"] == ["data"]
    assert tools["savepoint_secure_get_license"]["properties"]["data"]["type"] == "integer"

    assert validate(call("refund_order", order_id=1), "LLM04") == ("refund_order", {"order_id": 1})
    for invalid in (0, -1, 2**31, "5001"):
        assert validate(call("refund_order", order_id=invalid), "LLM04") is None
    assert validate(call("check_availability", game_id=0), "LLM04") is None
    assert validate(call("list_games", page=101), "LLM04") is None
    assert validate(call("savepoint_secure_get_license", data=0), "LLM04") == (
        "savepoint_secure_get_license", {"data": 0}
    )
