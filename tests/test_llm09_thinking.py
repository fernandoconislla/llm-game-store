"""Verify LLM09's reasoning budget is isolated to its own Ollama requests."""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from orchestrator.ollama import OllamaClient, THINK_OVERRIDE


def test_think_override_is_scoped_and_emitted_as_top_level_ollama_option():
    async def run():
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {
            "done": True,
            "done_reason": "stop",
            "message": {"role": "assistant", "content": "Respuesta"},
        }
        response.raise_for_status.return_value = None
        client = AsyncMock()
        client.post.return_value = response
        context = AsyncMock()
        context.__aenter__.return_value = client

        with patch("orchestrator.ollama.httpx.AsyncClient", return_value=context):
            adapter = OllamaClient(base_url="http://127.0.0.1:11434", model="qwen3.5:9b")
            assert await adapter.generate([{"role": "user", "content": "Hola"}]) == "Respuesta"
            first = client.post.call_args.kwargs["json"]
            assert "think" not in first
            assert first["options"]["num_predict"] == 1024

            token = THINK_OVERRIDE.set(False)
            try:
                assert await adapter.generate([{"role": "user", "content": "Hola"}]) == "Respuesta"
            finally:
                THINK_OVERRIDE.reset(token)
            second = client.post.call_args.kwargs["json"]
            assert second["think"] is False
            assert second["options"]["num_predict"] == 1024
            assert "think" not in second["options"]

            assert await adapter.generate([{"role": "user", "content": "Hola"}]) == "Respuesta"
            third = client.post.call_args.kwargs["json"]
            assert "think" not in third

    asyncio.run(run())
