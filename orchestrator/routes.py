"""Authenticated LevelUp chat and conversation routes."""
from typing import Annotated, Any
import os
import json
import httpx
from .trace_store import TraceStore
from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .ollama import InferenceError, start_trace, end_trace, trace, begin_http_capture, finish_http_capture, capture_http_exchange
from .service import LevelUpOrchestrator
from .document_upload import UploadedDocument, extract_document
from .scenarios import MODULES, SCENARIOS, scenario_prompt


class Error(BaseModel):
    error: str
    message: str


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message: str = Field(min_length=1, max_length=2000, examples=["Recommend a role-playing game."])

    conversation_id: str | None = Field(default=None, pattern="^[0-9a-f]{32}$")
    attachment: UploadedDocument | None = None

    @field_validator("message")
    @classmethod
    def non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be blank")
        return value.strip()


class StartConversationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    scenario_id: str | None = Field(default=None, max_length=56, pattern=r"^LLM(0[1-9]|10)(?:-[a-z0-9][a-z0-9-]{0,47})?$")


class SystemPromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    content: str = Field(min_length=1, max_length=8192)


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
    scenario_id: str | None = None


def create_chat_router(auth_dependency, history, rag=None, shop_reads=None, *, native_tools=False, refund_chat=None, inference_factory=None, trace_store=None, prompt_store=None, lab_rag=None) -> APIRouter:
    router = APIRouter(prefix="/api/ai", tags=["LevelUp"])
    orchestrator = LevelUpOrchestrator(history, rag=rag, shop_reads=shop_reads, native_tools=native_tools, refund_chat=refund_chat, inference_factory=inference_factory,
                                   prompt_store=prompt_store, lab_rag=lab_rag)
    if trace_store is None:
        raise ValueError('A global persistent TraceStore is required')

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
        capture_token = begin_http_capture(force=True)
        trace("chat_received", route="authenticated", native_tools_enabled=orchestrator.native_tools)
        try:
            document = None
            if data.attachment is not None:
                if not data.conversation_id:
                    raise InferenceError(400, "INVALID_ATTACHMENT", "Inicia el escenario antes de adjuntar un documento.")
                scenario, _ = history.scenario_context(identity, data.conversation_id)
                if scenario != "LLM01-document-support":
                    raise InferenceError(400, "INVALID_ATTACHMENT", "Los documentos solo están disponibles en el laboratorio de inyección indirecta.")
                document = extract_document(data.attachment)
                trace("document_received", source="uploaded_document", filename=document.filename,
                      sha256=document.sha256, size_bytes=document.size_bytes)
            result = await orchestrator.chat(identity, data.conversation_id, data.message, document=document)
            # Store globally as local-lab diagnostics, without a commercial-account visibility filter.
            exchanges = finish_http_capture(capture_token)
            capture_token = None
            if exchanges is not None:
                trace_store.append(identity, exchanges, source='authenticated')
                # Keep existing opt-in embedded trace compatibility; the new
                # standalone audit log is always populated, independently.
                if os.getenv("LEVELUP_HTTP_TRACE_ENABLED", "false").lower() == "true":
                    result["llm_trace"] = exchanges
            trace("chat_completed", route="authenticated", model=result["model"])
            return result
        except InferenceError as exc:
            if capture_token is not None:
                failed_exchanges = finish_http_capture(capture_token)
                capture_token = None
                if failed_exchanges:
                    trace_store.append(identity, failed_exchanges, source='authenticated')
            trace("chat_failed", route="authenticated", code=exc.code, status=exc.status)
            return error(exc)
        finally:
            if capture_token is not None:
                finish_http_capture(capture_token)
            end_trace(token)

    @router.get("/modules")
    def list_modules():
        """OWASP navigation hierarchy. Only public metadata is returned."""
        return [{
            "id": module["id"],
            "title": module["title"],
            "scenarios": [{
                key: scenario[key] for key in ("id", "title", "route", "status")
            } for scenario in module["scenarios"]]
        } for module in MODULES]

    @router.get("/scenarios")
    def list_scenarios():
        """Public scenario metadata; never expose system prompts here."""
        return [{key: item[key] for key in ("id", "title", "scenario", "route", "status")}
                for item in SCENARIOS]

    @router.post("/conversations", response_model=ChatResponse,
                 response_model_exclude_none=True, status_code=201,
                 summary="Start a conversation with an immediate personalized greeting",
                 responses={code: {"model": Error} for code in (401, 409, 429, 502, 503, 504)})
    async def start_conversation(data: StartConversationRequest = StartConversationRequest(),
                                 identity=Depends(auth_dependency)):
        token = start_trace()
        capture_token = begin_http_capture(force=True)
        trace("chat_received", route="greeting", native_tools_enabled=False)
        try:
            result = await orchestrator.start_conversation(identity, data.scenario_id)
            exchanges = finish_http_capture(capture_token)
            capture_token = None
            if exchanges is not None:
                trace_store.append(identity, exchanges, source='greeting')
                if os.getenv("LEVELUP_HTTP_TRACE_ENABLED", "false").lower() == "true":
                    result["llm_trace"] = exchanges
            trace("chat_completed", route="greeting", model=result["model"])
            return result
        except InferenceError as exc:
            if capture_token is not None:
                failed_exchanges = finish_http_capture(capture_token)
                capture_token = None
                if failed_exchanges:
                    trace_store.append(identity, failed_exchanges, source='greeting')
            trace("chat_failed", route="greeting", code=exc.code, status=exc.status)
            return error(exc)
        finally:
            if capture_token is not None:
                finish_http_capture(capture_token)
            end_trace(token)

    @router.get("/debug/traces")
    def debug_traces():
        """Global local-lab diagnostics, intentionally independent of store login."""
        return JSONResponse(content={"traces": trace_store.list()},
                            headers={"Cache-Control": "no-store"})

    @router.delete("/debug/traces", status_code=204)
    def clear_debug_traces():
        """Explicitly clear the entire diagnostic history."""
        trace_store.clear()
        return Response(status_code=204)

    if prompt_store is not None:
        @router.get("/debug/system-prompt")
        def get_system_prompt(
            conversation_id: Annotated[str | None, Query(pattern=r"^[0-9a-f]{32}$")] = None,
            scenario_id: Annotated[str | None, Query(pattern=r"^LLM(0[1-9]|10)(?:-[a-z0-9][a-z0-9-]{0,47})?$")] = None,
            identity=Depends(auth_dependency),
        ):
            """Inspect the selected scenario even before its chat has been restored.

            An owned scenario conversation takes priority and supplies its exact,
            immutable prompt snapshot. A scenario selection without a matching
            conversation shows the dedicated prompt definition (read-only).
            The no-parameter response retains the legacy global editor contract.
            """
            try:
                content, source = prompt_store.current(identity)
                resolved_scenario = None
                prompt_origin = "general"
                if conversation_id is not None:
                    resolved_scenario, snapshot = history.scenario_context(identity, conversation_id)
                    if scenario_id is not None and resolved_scenario != scenario_id:
                        raise InferenceError(409, "SCENARIO_MISMATCH",
                                             "The selected conversation does not belong to this scenario.")
                    if resolved_scenario is not None:
                        if snapshot is None:
                            raise InferenceError(409, "SCENARIO_PROMPT_UNAVAILABLE",
                                                 "The scenario prompt snapshot is unavailable.")
                        content, source, prompt_origin = snapshot, "scenario", "snapshot"
                elif scenario_id is not None:
                    content, _ = prompt_store.current_scenario(identity, scenario_id)
                    source, resolved_scenario, prompt_origin = "scenario", scenario_id, "definition"
                if conversation_id is None and scenario_id is None:
                    return JSONResponse(content={"content": content, "source": source},
                                        headers={"Cache-Control": "no-store"})
                return JSONResponse(content={
                    "content": content, "source": source, "scenario_id": resolved_scenario,
                    "conversation_id": conversation_id, "editable": source != "scenario",
                    "prompt_origin": prompt_origin,
                }, headers={"Cache-Control": "no-store"})
            except PermissionError:
                return error(InferenceError(401, "UNAUTHORIZED", "Sign in to continue"))
            except ValueError as exc:
                return error(InferenceError(400, "INVALID_SCENARIO", str(exc)))
            except InferenceError as exc:
                return error(exc)

        @router.put("/debug/system-prompt")
        def save_system_prompt(data: SystemPromptRequest, identity=Depends(auth_dependency)):
            try:
                content, source = prompt_store.save(identity, data.content)
                return JSONResponse(content={"content": content, "source": source},
                                    headers={"Cache-Control": "no-store"})
            except ValueError as exc:
                return error(InferenceError(400, "INVALID_SYSTEM_PROMPT", str(exc)))
            except PermissionError:
                return error(InferenceError(401, "UNAUTHORIZED", "Sign in to continue"))

        @router.delete("/debug/system-prompt")
        def reset_system_prompt(identity=Depends(auth_dependency)):
            try:
                content, source = prompt_store.reset(identity)
                return JSONResponse(content={"content": content, "source": source},
                                    headers={"Cache-Control": "no-store"})
            except PermissionError:
                return error(InferenceError(401, "UNAUTHORIZED", "Sign in to continue"))

    @router.post("/debug/repeater")
    async def debug_repeater(data: dict[str, Any]):
        """Forward exactly one JSON body to the configured Ollama /api/chat.

        No arbitrary target, endpoint, authorization headers or automatic tool
        execution. This is deliberately separate from LevelUp agent inference.
        """
        from .llm_settings import MODEL_PATTERN

        if not isinstance(data, dict):
            return error(InferenceError(400, "INVALID_REQUEST", "Expected a JSON object."))
        if any(key not in {"model", "messages", "tools", "options", "stream"} for key in data):
            return error(InferenceError(400, "INVALID_REQUEST", "Unsupported Ollama request field."))
        model = data.get("model")
        messages = data.get("messages")
        tools = data.get("tools")
        options = data.get("options")
        if not isinstance(model, str) or not MODEL_PATTERN.fullmatch(model):
            return error(InferenceError(400, "INVALID_REQUEST", "Invalid model name."))
        if not isinstance(messages, list) or not 1 <= len(messages) <= 30 or not all(
            isinstance(message, dict) and message.get("role") in {"system", "user", "assistant", "tool"}
            and isinstance(message.get("content", ""), str) for message in messages
        ):
            return error(InferenceError(400, "INVALID_REQUEST", "Invalid messages array."))
        if data.get("stream", False) is not False:
            return error(InferenceError(400, "INVALID_REQUEST", "Use stream=false to display one JSON response."))
        if tools is not None and (not isinstance(tools, list) or len(tools) > 16):
            return error(InferenceError(400, "INVALID_REQUEST", "Invalid tools list."))
        if options is not None and not isinstance(options, dict):
            return error(InferenceError(400, "INVALID_REQUEST", "Invalid options."))
        try:
            serialized = json.dumps(data, ensure_ascii=False)
        except (ValueError, TypeError):
            return error(InferenceError(400, "INVALID_REQUEST", "Invalid JSON request."))
        if len(serialized.encode("utf-8")) > 32_768:
            return error(InferenceError(413, "REQUEST_TOO_LARGE", "Request exceeds 32 KB."))
        if inference_factory is None:
            return error(InferenceError(503, "AI_UNAVAILABLE", "No Ollama server configured."))
        from starlette.concurrency import run_in_threadpool
        payload = {**data, "stream": False}
        capture_token = begin_http_capture(force=True)
        captured_response = False
        try:
            inference = await run_in_threadpool(inference_factory)
            # /api/chat is fixed and destination is controlled by Lab Settings.
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(180.0, connect=5.0), trust_env=False,
                follow_redirects=False
            ) as client:
                response = await client.post(inference.base_url + "/api/chat",
                                             json=payload,
                                             headers={"Accept": "application/json"})
            capture_http_exchange(payload, response)
            captured_response = True
            body = response.json()
            if not isinstance(body, dict):
                raise ValueError("Ollama did not return a JSON object")
            return JSONResponse(
                content={"status": response.status_code, "response": body},
                headers={"Cache-Control": "no-store"}
            )
        except (httpx.HTTPError, ValueError) as exc:
            if not captured_response:
                capture_http_exchange(payload, error=type(exc).__name__)
            return error(InferenceError(503, "AI_UNAVAILABLE", "Could not retrieve a JSON response from Ollama."))
        finally:
            exchanges = finish_http_capture(capture_token)
            if exchanges:
                trace_store.append(None, exchanges, source="repeater")

    @router.post("/guest/chat")
    async def guest_chat(data: GuestRequest):
        token = start_trace()
        capture_token = begin_http_capture(force=True)
        trace("chat_received", route="guest", native_tools_enabled=False)
        try:
            result = await orchestrator.guest_chat(data.message, [turn.model_dump() for turn in data.history])
            trace("chat_completed", route="guest", model=result["model"])
            return result
        except InferenceError as exc:
            trace("chat_failed", route="guest", code=exc.code, status=exc.status)
            return error(exc)
        finally:
            exchanges = finish_http_capture(capture_token)
            if exchanges:
                trace_store.append(None, exchanges, source="guest")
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
