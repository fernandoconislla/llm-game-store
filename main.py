"""Composition root for the store API and LevelUp assistant."""
import os
from backend.main import create_app as create_store_app
from backend.db import transaction
from backend.refunds import refund_order, refund_status
from backend.assistant_reads import StoreAssistantReads
from orchestrator.refund_chat import RefundConversation
from orchestrator.conversation import ConversationManager
from orchestrator.routes import create_chat_router
from orchestrator.rag import RagPipeline
from frontend_site import mount_frontend


def create_app(*, rag=None, **kwargs):
    path = kwargs.get("db_path") or os.environ.get("SQLITE_PATH", "./data/llm-game-store.sqlite")
    history = ConversationManager(lambda: transaction(path))
    pipeline = rag if rag is not None else RagPipeline.from_env()
    shop_reads = StoreAssistantReads(path)
    native_tools = os.getenv("OLLAMA_TOOLS_ENABLED", "").lower() == "true"
    refunds = RefundConversation(refund_status, refund_order)
    app = create_store_app(extra_router_factory=lambda auth: create_chat_router(
        auth, history, pipeline, shop_reads, native_tools=native_tools, refund_chat=refunds),
        extra_startup=history.initialize, **kwargs)
    app.openapi_tags.append({
        "name": "LevelUp", "description": "AI assistant, independent of commercial services",
    })
    mount_frontend(app)
    return app


app = create_app()
