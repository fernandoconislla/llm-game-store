"""Local Ollama transport. No access to the store database or credentials."""
import os

import httpx

from .prompts import SYSTEM_PROMPT


class InferenceError(Exception):
    """A controlled failure of the model service."""

    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)


class OllamaClient:
    def __init__(self, base_url: str | None = None, model: str | None = None):
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL") or "mistral:7b"

    async def generate(self, message: str) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": message},
            ],
            "stream": False,
            "options": {"temperature": 0.3, "num_ctx": 4096, "num_predict": 512},
        }
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(180.0, connect=5.0), trust_env=False,
                follow_redirects=False,
            ) as client:
                response = await client.post(f"{self.base_url}/api/chat", json=payload)
                response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise InferenceError(504, "AI_TIMEOUT", "LevelUp took too long to respond.") from exc
        except httpx.HTTPError as exc:
            raise InferenceError(503, "AI_UNAVAILABLE", "LevelUp is temporarily unavailable. Verify that the local model is running.") from exc

        try:
            result = response.json()
            if result.get("done") is not True:
                raise ValueError("Incomplete model response")
            reply = result["message"]["content"]
            if not isinstance(reply, str) or not reply.strip():
                raise ValueError("Empty model response")
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise InferenceError(502, "AI_INVALID_RESPONSE", "LevelUp returned an invalid response.") from exc
        return reply.strip()
