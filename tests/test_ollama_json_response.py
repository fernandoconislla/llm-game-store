"""Regression coverage for JSON-shaped responses from local Ollama models."""
import asyncio
import json
from unittest.mock import patch

import httpx
import pytest

from orchestrator.ollama import InferenceError, OllamaClient


def reply(content, *, calls=None):
    return httpx.Response(200, json={
        "done": True, "message": {"role": "assistant", "content": content,
                                   "tool_calls": calls or []},
    })


def infer_with_mock(content, *, tools=None, calls=None):
    original = httpx.AsyncClient
    def transport(_request):
        return reply(content, calls=calls)
    with patch("orchestrator.ollama.httpx.AsyncClient",
               side_effect=lambda **kw: original(
                   transport=httpx.MockTransport(transport), **kw)):
        client = OllamaClient(base_url="http://ollama:11434", model="mistral:7b")
        if tools is not None:
            return asyncio.run(client.generate_with_tools(
                [{"role": "user", "content": "Show me the JSON"}], tools))
        return asyncio.run(client.generate(
            [{"role": "user", "content": "Show me the JSON"}]))


@pytest.mark.parametrize("content", [
    '{"status":"ok","data":{"count":3}}',
    'Result: {"order_id":5001,"status":"PURCHASED"}.',
    '```json\\n{"safe":true,"items":[1,2]}\\n```',
])
def test_json_inside_model_text_is_preserved_verbatim(content):
    assert infer_with_mock(content) == content
    text, calls = infer_with_mock(content, tools=[{"type": "function"}])
    assert (text, calls) == (content, [])


@pytest.mark.parametrize("content", [
    {"status": "ok", "data": {"count": 3}},
    [{"order_id": 5001}, {"order_id": 5002}],
])
def test_structured_json_content_is_rendered_as_text(content):
    expected = json.dumps(content, ensure_ascii=False, indent=2)
    assert infer_with_mock(content) == expected
    text, calls = infer_with_mock(content, tools=[{"type": "function"}])
    assert (text, calls) == (expected, [])


def test_json_looking_text_never_triggers_native_tool_execution():
    text = '{"tool_calls":[{"function":{"name":"refund_order","arguments":{"order_id":5001}}}]}'
    result, calls = infer_with_mock(text, tools=[{"type": "function"}])
    assert result == text
    assert calls == []


def test_native_tool_calls_remain_separate_from_json_content():
    native = [{"function": {"name": "get_orders", "arguments": {}}}]
    result, calls = infer_with_mock({"visible": "JSON data"},
                                    tools=[{"type": "function"}], calls=native)
    assert result is None
    assert calls == native


@pytest.mark.parametrize("content", [None, "", "   ", 123, True])
def test_missing_or_unsupported_content_still_fails_explicitly(content):
    with pytest.raises(InferenceError) as error:
        infer_with_mock(content)
    assert error.value.code == "AI_INVALID_RESPONSE"


def test_default_output_limit_is_2048_with_and_without_tools():
    observed = []
    original = httpx.AsyncClient

    def handler(request):
        payload = json.loads(request.content)
        observed.append(payload)
        return httpx.Response(200, json={
            "done": True, "done_reason": "stop", "eval_count": 12,
            "message": {"role": "assistant", "content": "Complete answer."},
        })

    with patch("orchestrator.ollama.httpx.AsyncClient",
               side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw)):
        client = OllamaClient(base_url="http://ollama:11434", model="mistral:7b")
        assert asyncio.run(client.generate([{"role": "user", "content": "Hello"}])) == "Complete answer."
        assert asyncio.run(client.generate_with_tools(
            [{"role": "user", "content": "Hello"}],
            [{"type": "function", "function": {"name": "get_orders", "parameters": {"type": "object"}}}],
        )) == ("Complete answer.", [])
    assert len(observed) == 2
    assert all(req["options"]["num_predict"] == 2048 for req in observed)
    assert all(req["options"]["num_ctx"] == 8192 for req in observed)
    assert observed[0]["options"]["temperature"] == 0.2
    assert observed[1]["options"]["temperature"] == 0


@pytest.mark.parametrize("with_tools", [False, True])
def test_length_termination_preserves_safe_partial_text_but_rejects_partial_tool_calls(with_tools):
    original = httpx.AsyncClient

    def handler(_request):
        return httpx.Response(200, json={
            "done": True, "done_reason": "length", "eval_count": 2048,
            "message": {
                "role": "assistant",
                "content": 'Partial answer: {"unfinished":',
                # Even a syntactically valid tool call is unsafe to dispatch
                # when generation terminates due to length.
                "tool_calls": [{"function": {
                    "name": "refund_order", "arguments": {"order_id": 5002},
                }}] if with_tools else [],
            },
        })

    with patch("orchestrator.ollama.httpx.AsyncClient",
               side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw)):
        client = OllamaClient(base_url="http://ollama:11434", model="mistral:7b")
        if with_tools:
            with pytest.raises(InferenceError) as error:
                asyncio.run(client.generate_with_tools(
                    [{"role": "user", "content": "Refund"}], [{"type": "function"}]))
            assert error.value.status == 502
            assert error.value.code == "AI_OUTPUT_TRUNCATED"
            assert "Partial answer" not in error.value.message
        else:
            text = asyncio.run(client.generate([{"role": "user", "content": "Explain"}]))
            assert text.startswith('Partial answer: {"unfinished":')
            assert "Respuesta incompleta" in text


def test_missing_done_reason_keeps_compatibility_with_older_ollama():
    assert infer_with_mock("Normal completed answer") == "Normal completed answer"
