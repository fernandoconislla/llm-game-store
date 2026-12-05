"""Coordinates conversation context and model inference."""
import asyncio
from starlette.concurrency import run_in_threadpool

from .ollama import InferenceError, OllamaClient
from .prompts import SYSTEM_PROMPT

CONTEXT_BYTES = 2800


def build_messages(history, message):
    remaining = CONTEXT_BYTES - len(message.encode("utf-8"))
    if remaining < 0:
        raise InferenceError(400, "VALIDATION_ERROR", "Message is too large.")
    selected = []
    for i in range(len(history)-2, max(-1, len(history)-14), -2):
        pair = history[i:i+2]
        cost = sum(len(m["content"].encode("utf-8")) for m in pair)
        if cost > remaining:
            break
        selected = pair + selected
        remaining -= cost
    return [{"role":"system","content":SYSTEM_PROMPT}, *selected,
            {"role":"user","content":message}]


class LevelUpOrchestrator:
    def __init__(self, history, inference=None):
        self.history = history
        self.inference = inference or OllamaClient()
        self.lock = asyncio.Lock()

    async def chat(self, identity, conversation_id, message):
        if self.lock.locked():
            raise InferenceError(429, "AI_BUSY", "LevelUp is processing another request.")
        async with self.lock:
            history = await run_in_threadpool(self.history.prepare, identity, conversation_id)
            reply = await self.inference.generate(build_messages(history, message))
            cid = await run_in_threadpool(self.history.append, identity, conversation_id,
                                          len(history), message, reply)
        return {"assistant":"LevelUp","message":reply,"model":self.inference.model,"conversation_id":cid}
