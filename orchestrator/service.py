"""Coordinates prompt assembly and model inference without commercial dependencies."""
import asyncio

from .ollama import InferenceError, OllamaClient
from .prompts import SYSTEM_PROMPT


class LevelUpOrchestrator:
    def __init__(self, inference: OllamaClient | None = None):
        self.inference = inference or OllamaClient()
        self.lock = asyncio.Lock()

    async def chat(self, message: str) -> dict:
        if self.lock.locked():
            raise InferenceError(429, "AI_BUSY", "LevelUp is processing another request.")
        async with self.lock:
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": message},
            ]
            reply = await self.inference.generate(messages)
        return {"assistant": "LevelUp", "message": reply, "model": self.inference.model}
