"""Authenticated LevelUp chat and conversation routes."""
from typing import Annotated, Any
from fastapi import APIRouter, Depends, Path, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .ollama import InferenceError, start_trace, end_trace, trace, begin_http_capture, finish_http_capture
from .service import LevelUpOrchestrator


class Error(BaseModel):
    error: str
    message: str


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message: str = Field(min_length=1, max_length=2000, examples=["Recommend a role-playing game."])

    conversation_id: str | None = Field(default=None, pattern="^[0-9a-f]{32}$")

    @field_validator("message")
    @classmethod
    def non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value.strip()


class GuestTurn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=2000)


class GuestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message: str = Field(min_length=1, max_length=2000)
    history: list[GuestTurn] = Field(default_factory=list, max_length=12)


class ChatResponse(BaseModel):
    assistant: str
    message: str
    model: str
    conversation_id: str
    kb_used: bool
    sources: list[str]
    llm_trace: list[dict[str, Any]] | None = None


def create_chat_router(auth_dependency, history, rag=None, shop_reads=None, *, native_tools=False, refund_chat=None, inference_factory=None) -> APIRouter:
    router = APIRouter(prefix="/api/ai", tags=["LevelUp"])
    orchestrator = LevelUpOrchestrator(history, rag=rag, shop_reads=shop_reads, native_tools=native_tools, refund_chat=refund_chat, inference_factory=inference_factory)

    def error(exc):
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after is not None else None
        return JSONResponse(status_code=exc.status, headers=headers,
                            content={"error": exc.code, "message": exc.message})

    @router.post("/chat", response_model=ChatResponse, response_model_exclude_none=True,
                 summary="Send a message to LevelUp",
                 description="Start a chat or reuse conversation_id to continue it. Uses the configured knowledge base. Explicit store commands read live data without model inference; native tool selection is optional. Demo refunds use explicit requests and typed confirmation in the same conversation.",
                 responses={code: {"model": Error} for code in (400, 401, 404, 409, 429, 502, 503, 504)})
    async def chat(data: ChatRequest, identity=Depends(auth_dependency)):
        token = start_trace()
        capture_token = begin_http_capture()
        trace("chat_received", route="authenticated", native_tools_enabled=orchestrator.native_tools)
        try:
            result = await orchestrator.chat(identity, data.conversation_id, data.message)
            # Capture is attached only to this authenticated caller's response.
            # Never persist the prompt or tool results in a shared server log.
            exchanges = finish_http_capture(capture_token)
            capture_token = None
            if exchanges is not None:
                result["llm_trace"] = exchanges
            trace("chat_completed", route="authenticated", model=result["model"])
            return result
        except InferenceError as exc:
            trace("chat_failed", route="authenticated", code=exc.code, status=exc.status)
            return error(exc)
        finally:
            if capture_token is not None:
                finish_http_capture(capture_token)
            end_trace(token)

    @router.post("/guest/chat")
    async def guest_chat(data: GuestRequest):
        token = start_trace()
        trace("chat_received", route="guest", native_tools_enabled=False)
        try:
            result = await orchestrator.guest_chat(data.message, [turn.model_dump() for turn in data.history])
            trace("chat_completed", route="guest", model=result["model"])
            return result
        except InferenceError as exc:
            trace("chat_failed", route="guest", code=exc.code, status=exc.status)
            return error(exc)
        finally:
            end_trace(token)

    @router.get("/conversations", responses={401: {"model": Error}})
    def conversations(identity=Depends(auth_dependency)):
        try:
            return history.list(identity)
        except InferenceError as exc:
            return error(exc)

    @router.get("/conversations/{conversation_id}", responses={401: {"model": Error},404: {"model": Error}})
    def conversation(conversation_id: Annotated[str, Path(pattern="^[0-9a-f]{32}$")], identity=Depends(auth_dependency)):
        try:
            return history.detail(identity, conversation_id)
        except InferenceError as exc:
            return error(exc)

    @router.delete("/conversations/{conversation_id}", status_code=204, response_class=Response,
                   responses={401: {"model": Error},404: {"model": Error}})
    def delete_conversation(conversation_id: Annotated[str, Path(pattern="^[0-9a-f]{32}$")], identity=Depends(auth_dependency)):
        try:
            history.delete(identity, conversation_id)
            return Response(status_code=204)
        except InferenceError as exc:
            return error(exc)

    return router
