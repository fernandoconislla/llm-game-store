"""Local Ollama transport. No access to the store database or credentials."""
import os
import json
from .timeouts import timeout_seconds
import logging
import secrets
from copy import deepcopy
from contextvars import ContextVar

import httpx

TRACE_ID = ContextVar("levelup_trace_id", default="-")
# Temporary per-request HTTP capture. Never shared between users or written
# to application logs. Only enabled explicitly for a trusted local lab.
HTTP_CAPTURE = ContextVar("levelup_http_capture", default=None)
# Task-local output budget; never mutate a shared OllamaClient instance.
NUM_PREDICT_OVERRIDE = ContextVar("levelup_num_predict_override", default=None)
# Explicit reasoning setting, isolated per request. None preserves the model default.
THINK_OVERRIDE = ContextVar("levelup_think_override", default=None)


def begin_http_capture(*, force=False):
    active = force or os.getenv("LEVELUP_HTTP_TRACE_ENABLED", "false").lower() == "true"
    exchanges = [] if active else None
    return HTTP_CAPTURE.set(exchanges)


def finish_http_capture(token):
    exchanges = HTTP_CAPTURE.get()
    HTTP_CAPTURE.reset(token)
    return exchanges


def capture_http_exchange(payload, response=None, *, error=None):
    """Keep failed Ollama requests inspectable without logging sensitive payloads."""
    exchanges = HTTP_CAPTURE.get()
    if exchanges is None:
        return
    if response is None:
        result = {"error": error or "TRANSPORT_ERROR", "detail": "No HTTP response received"}
        status = None
    else:
        status = response.status_code
        try:
            result = deepcopy(response.json())
        except ValueError:
            result = {"error": "NON_JSON_RESPONSE",
                      "content_type": response.headers.get("content-type", ""),
                      "body_size": len(response.content)}
    exchanges.append({
        "method": "POST",
        "path": "/api/chat",
        "request": deepcopy(payload),
        "status": status,
        "response": result,
    })

logger = logging.getLogger("uvicorn.error")


def start_trace():
    return TRACE_ID.set(secrets.token_hex(5))


def end_trace(token):
    TRACE_ID.reset(token)


def trace(event, **fields):
    """Metadata only: never log prompts, messages, JWTs, tool arguments or results."""
    if os.getenv("LEVELUP_TRACE_ENABLED", "true").lower() != "true":
        return
    details = " ".join(f"{key}={value}" for key, value in fields.items())
    logger.info("LevelUp trace=%s event=%s %s", TRACE_ID.get(), event, details)


class InferenceError(Exception):
    """A controlled failure of the model service."""

    def __init__(self, status: int, code: str, message: str, *, retry_after: int | None = None):
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = retry_after
        super().__init__(message)


class ToolsUnsupported(Exception):
    """The configured model cannot accept native tool definitions."""


class OllamaClient:
    def __init__(self, base_url: str | None = None, model: str | None = None):
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL") or "mistral:7b"

    async def _request(self, messages, tools=None):
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0 if NUM_PREDICT_OVERRIDE.get() == 8192 else 0.2,
                        "num_ctx": 8192, "num_predict": NUM_PREDICT_OVERRIDE.get() or 2048},
        }
        if THINK_OVERRIDE.get() is not None:
            payload["think"] = THINK_OVERRIDE.get()
        if tools:
            payload["tools"] = tools
            payload["options"]["temperature"] = 0
        trace("ollama_send", model=self.model, tools_enabled=bool(tools),
              tool_definitions=len(tools) if tools else 0, message_count=len(messages))
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(timeout_seconds('OLLAMA_INFERENCE_TIMEOUT', 180), connect=timeout_seconds('OLLAMA_CONNECT_TIMEOUT', 5)), trust_env=False,
                follow_redirects=False,
            ) as client:
                response = await client.post(f"{self.base_url}/api/chat", json=payload)
                trace("ollama_http_response", status=response.status_code)
                # Record the exact wire-level JSON only in this authenticated
                # request's isolated capture; do not emit it to Docker logs.
                capture_http_exchange(payload, response)

                if tools and response.status_code == 400:
                    try:
                        error = response.json().get("error", "")
                    except (ValueError, AttributeError):
                        error = ""
                    if isinstance(error, str) and "does not support tools" in error.lower():
                        raise ToolsUnsupported
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            capture_http_exchange(payload, error="OLLAMA_TIMEOUT")
            trace("ollama_transport_error", reason="timeout")
            raise InferenceError(504, "AI_TIMEOUT", "LevelUp took too long to respond.") from exc
        except httpx.HTTPError as exc:
            if not isinstance(exc, httpx.HTTPStatusError):
                capture_http_exchange(payload, error=type(exc).__name__)
            trace("ollama_transport_error", reason=type(exc).__name__)
            raise InferenceError(503, "AI_UNAVAILABLE", "LevelUp is temporarily unavailable. Verify that the local model is running.") from exc

        try:
            result = response.json()
            if result.get("done") is not True:
                raise ValueError("Incomplete model response")
            reply = result["message"]
            if not isinstance(reply, dict):
                raise ValueError("Invalid model message")
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise InferenceError(502, "AI_INVALID_RESPONSE", "LevelUp returned an invalid response.") from exc
        calls = reply.get("tool_calls")
        done_reason = result.get("done_reason")
        eval_count = result.get("eval_count")
        trace("ollama_model_response", tool_calls=len(calls) if isinstance(calls, list) else "invalid",
              content_present=bool(reply.get("content")),
              format="native_tools" if isinstance(calls, list) and calls else "message_content",
              done_reason=done_reason if isinstance(done_reason, str) else "unknown",
              eval_count=eval_count if isinstance(eval_count, int) and eval_count >= 0 else "unknown")
        # Keep useful partial prose visible and persisted in chat history.
        # A truncated tool call is never safe to dispatch.
        if done_reason == "length":
            if calls:
                raise InferenceError(502, "AI_OUTPUT_TRUNCATED",
                                     "LevelUp reached its response length limit before completing an operation.")
            content = reply.get("content")
            if isinstance(content, (dict, list)):
                content = json.dumps(content, ensure_ascii=False, indent=2)
            if not isinstance(content, str) or not content.strip():
                raise InferenceError(502, "AI_OUTPUT_TRUNCATED",
                                     "LevelUp reached its response length limit without producing a text response.")
            reply = {**reply, "content": content.rstrip() +
                     "\n\n---\n\n⚠️ Respuesta incompleta: LevelUp alcanzó el límite de generación. Se muestra el texto producido hasta ese momento."}
        return reply

    @staticmethod
    def _content(message):
        content = message.get("content")
        # Ollama normally returns a string. Some model adapters return a JSON
        # value directly instead. Display such values as inert text, never
        # interpret them as application commands or tool invocations.
        if isinstance(content, (dict, list)):
            content = json.dumps(content, ensure_ascii=False, indent=2)
        if not isinstance(content, str) or not content.strip():
            raise InferenceError(502, "AI_INVALID_RESPONSE", "LevelUp returned an invalid response.")
        return content.strip()

    async def generate(self, messages: list[dict[str, str]]) -> str:
        return self._content(await self._request(messages))

    async def generate_with_tools(self, messages, tools):
        result = await self._request(messages, tools)
        calls = result.get("tool_calls", [])
        if not isinstance(calls, list):
            raise InferenceError(502, "AI_INVALID_RESPONSE", "LevelUp returned an invalid response.")
        return (None, calls) if calls else (self._content(result), [])
