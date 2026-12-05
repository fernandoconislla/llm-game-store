"""Composition root for the store API and LevelUp assistant."""
from backend.main import create_app as create_store_app
from orchestrator.routes import create_chat_router


def create_app(**kwargs):
    app = create_store_app(extra_router_factory=create_chat_router, **kwargs)
    app.openapi_tags.append({
        "name": "LevelUp", "description": "AI assistant, independent of commercial services",
    })
    return app


app = create_app()
