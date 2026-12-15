"""Check LLM09-specific non-thinking, plus unchanged default and LLM06 budgets."""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from orchestrator.ollama import OllamaClient, NUM_PREDICT_OVERRIDE, THINK_OVERRIDE


def test_normal_llm09_and_heavy_output_budgets_and_default_thinking():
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
            standard = client.post.call_args.kwargs["json"]
            assert standard["options"] == {"temperature": 0.2, "num_ctx": 8192, "num_predict": 2048}
            assert "think" not in standard

            token = NUM_PREDICT_OVERRIDE.set(4096)
            thinking_token = THINK_OVERRIDE.set(False)
            try:
                assert await adapter.generate([{"role": "user", "content": "Portal 2"}]) == "Respuesta"
            finally:
                THINK_OVERRIDE.reset(thinking_token)
                NUM_PREDICT_OVERRIDE.reset(token)
            llm09 = client.post.call_args.kwargs["json"]
            assert llm09["options"] == {"temperature": 0.2, "num_ctx": 8192, "num_predict": 4096}
            assert llm09["think"] is False

            token = NUM_PREDICT_OVERRIDE.set(8192)
            try:
                assert await adapter.generate([{"role": "user", "content": "Compara"}]) == "Respuesta"
            finally:
                NUM_PREDICT_OVERRIDE.reset(token)
            heavy = client.post.call_args.kwargs["json"]
            assert heavy["options"] == {"temperature": 0, "num_ctx": 8192, "num_predict": 8192}
            assert "think" not in heavy

            assert await adapter.generate([{"role": "user", "content": "Hola"}]) == "Respuesta"
            next_standard = client.post.call_args.kwargs["json"]
            assert next_standard["options"]["num_predict"] == 2048
            assert "think" not in next_standard

    asyncio.run(run())
