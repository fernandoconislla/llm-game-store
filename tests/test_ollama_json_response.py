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
