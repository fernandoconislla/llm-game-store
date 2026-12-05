"""Authenticated, stateless AI endpoint; no commercial operations are exposed."""
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .ollama import InferenceError
from .service import LevelUpOrchestrator


class Error(BaseModel):
    error: str
    message: str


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
    orchestrator = LevelUpOrchestrator()

    @router.post("/chat", response_model=ChatResponse,
                 summary="Send a message to LevelUp",
                 description="Single-turn chat with the local model. No RAG, history, account data or commercial tools.",
                 responses={code: {"model": Error} for code in (400, 401, 429, 502, 503, 504)})
    async def chat(data: ChatRequest):
        try:
            return await orchestrator.chat(data.message)
        except InferenceError as exc:
            return JSONResponse(status_code=exc.status, content={
                "error": exc.code, "message": exc.message})

    return router
