"""Authenticated, stateless AI endpoint; no commercial operations are exposed."""
import asyncio

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..models import Error
from .ollama import InferenceError, OllamaClient


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message: str = Field(min_length=1, max_length=2000, examples=["Recommend a role-playing game."])

    @field_validator("message")
    @classmethod
    def non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value.strip()


class ChatResponse(BaseModel):
    assistant: str
    message: str
    model: str


def create_chat_router(auth_dependency) -> APIRouter:
    router = APIRouter(prefix="/api/ai", tags=["LevelUp"], dependencies=[Depends(auth_dependency)])
    inference = OllamaClient()
    lock = asyncio.Lock()

    @router.post("/chat", response_model=ChatResponse,
                 summary="Send a message to LevelUp",
                 description="Single-turn chat with the local model. No RAG, history, account data or commercial tools.",
                 responses={code: {"model": Error} for code in (400, 401, 429, 502, 503, 504)})
    async def chat(data: ChatRequest):
        if lock.locked():
            return JSONResponse(status_code=429, content={
                "error": "AI_BUSY", "message": "LevelUp is processing another request."})
        async with lock:
            try:
                reply = await inference.generate(data.message)
            except InferenceError as exc:
                return JSONResponse(status_code=exc.status, content={
                    "error": exc.code, "message": exc.message})
        return ChatResponse(assistant="LevelUp", message=reply, model=inference.model)

    return router
