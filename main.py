"""Composition root for the store API and LevelUp assistant."""
import os
from backend.main import create_app as create_store_app
from backend.db import transaction
from orchestrator.conversation import ConversationManager
from orchestrator.routes import create_chat_router
from orchestrator.rag import RagPipeline


def create_app(*, rag=None, **kwargs):
    path = kwargs.get("db_path") or os.environ.get("SQLITE_PATH", "./data/llm-game-store.sqlite")
    history = ConversationManager(lambda: transaction(path))
    pipeline = rag if rag is not None else RagPipeline.from_env()
    app = create_store_app(extra_router_factory=lambda auth: create_chat_router(auth, history, pipeline),
                           extra_startup=history.initialize, **kwargs)
    app.openapi_tags.append({
        "name": "LevelUp", "description": "AI assistant, independent of commercial services",
    })
    return app


app = create_app()
