"""Local Ollama transport. No access to the store database or credentials."""
import os

import httpx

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
            "options": {"temperature": 0.3, "num_ctx": 4096, "num_predict": 512},
        }
        if tools:
            payload["tools"] = tools
            payload["options"]["temperature"] = 0
            payload["options"]["num_predict"] = 384
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(180.0, connect=5.0), trust_env=False,
                follow_redirects=False,
            ) as client:
                response = await client.post(f"{self.base_url}/api/chat", json=payload)
                if tools and response.status_code == 400:
                    try:
                        error = response.json().get("error", "")
                    except (ValueError, AttributeError):
                        error = ""
                    if isinstance(error, str) and "does not support tools" in error.lower():
                        raise ToolsUnsupported
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise InferenceError(504, "AI_TIMEOUT", "LevelUp took too long to respond.") from exc
        except httpx.HTTPError as exc:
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
        return reply

    @staticmethod
    def _content(message):
        content = message.get("content")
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
