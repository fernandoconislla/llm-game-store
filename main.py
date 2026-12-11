"""Composition root for the store API and LevelUp assistant."""
import os
from backend.main import create_app as create_store_app
from backend.db import transaction, reset_lab_data
from backend.refunds import refund_order, refund_status
from backend.assistant_reads import StoreAssistantReads
from backend.assistant_operations import StoreAssistantOperations
from backend.savepoint_lab import ensure_savepoint_inventory
from orchestrator.refund_chat import RefundConversation
from orchestrator.conversation import ConversationManager
from orchestrator.routes import create_chat_router
from orchestrator.rag import RagPipeline
from orchestrator.llm05_lab import LLM05Lab, create_llm05_admin_router
from orchestrator.llm_settings import LLMSettings
from orchestrator.settings_routes import create_settings_router
from orchestrator.trace_store import TraceStore
from orchestrator.prompt_store import PromptStore
from frontend_site import mount_frontend


def create_app(*, rag=None, settings_secret=None, **kwargs):
    path = kwargs.get("db_path") or os.environ.get("SQLITE_PATH", "./data/llm-game-store.sqlite")
    history = ConversationManager(lambda: transaction(path))
    local_open = os.getenv('LAB_SETTINGS_LOCAL_OPEN', 'false').lower() == 'true'
    settings = LLMSettings(lambda: transaction(path), local_open=local_open)
    pipeline = rag if rag is not None else RagPipeline.from_env()
    llm05_lab = LLM05Lab(path, rag=pipeline) if os.getenv('LLM05_LAB_ENABLED', 'false').lower() == 'true' else None
    shop_reads = StoreAssistantOperations(path, StoreAssistantReads(path))
    native_tools = os.getenv("OLLAMA_TOOLS_ENABLED", "true").lower() == "true"
    refunds = RefundConversation(refund_status, refund_order)
    trace_store = TraceStore()
    prompt_store = PromptStore(lambda: transaction(path))

    def reset_all_lab_data():
        reset_lab_data(path)
        ensure_savepoint_inventory(path)
        trace_store.clear_all()
        if llm05_lab is not None:
            llm05_lab.reset()
    def router_factory(auth):
        router = create_chat_router(auth, history, pipeline, shop_reads,
                                    native_tools=native_tools, refund_chat=refunds,
                                    inference_factory=settings.client, trace_store=trace_store,
                                    prompt_store=prompt_store,
                                    lab_rag=llm05_lab.pipeline if llm05_lab is not None else None)
        # Include outside /api/ai prefix by using an unprefixed parent.
        from fastapi import APIRouter
        combined = APIRouter()
        combined.include_router(router)
        if llm05_lab is not None:
            combined.include_router(create_llm05_admin_router(llm05_lab))
            from fastapi import Depends
            @combined.post("/api/ai/llm05/leave")
            def leave_llm05(identity=Depends(auth)):
                """Reset only LLM05 training knowledge on authenticated scenario exit."""
                llm05_lab.restore_document()
                return {"status": "restored", "scenario_id": "LLM05"}
        combined.include_router(create_settings_router(settings, secret=settings_secret,
                                                        native_tools=native_tools, local_open=local_open,
                                                        auth_dependency=auth, reset_lab=reset_all_lab_data,
                                                         prompt_store=prompt_store))
        return combined

    def initialize():
        ensure_savepoint_inventory(path)
        history.initialize()
        settings.initialize()
        prompt_store.initialize()
        if llm05_lab is not None:
            llm05_lab.initialize()

    app = create_store_app(extra_router_factory=router_factory, extra_startup=initialize,
                           extra_reset=llm05_lab.reset if llm05_lab is not None else None,
                           **kwargs)
    app.openapi_tags.append({
        "name": "LevelUp", "description": "AI assistant, independent of commercial services",
    })
    mount_frontend(app)
    return app


app = create_app()
