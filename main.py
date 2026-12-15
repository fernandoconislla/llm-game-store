"""Composition root for the store API and LevelUp assistant."""
import os
from contextlib import closing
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
from backend.db import connect, current_reset_generation
from backend.security import make_token
from orchestrator.scenarios import SCENARIO_BY_ID
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from frontend_site import mount_frontend


class ScenarioActivation(BaseModel):
    scenario_id: str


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
    trace_store = TraceStore(path)
    prompt_store = PromptStore(lambda: transaction(path))

    def after_reset():
        ensure_savepoint_inventory(path)
        if llm05_lab is not None:
            llm05_lab.reset()
        if pipeline is not None and hasattr(pipeline, "_public_chunks"):
            pipeline._public_chunks = None

    def reset_all_lab_data():
        knowledge_snapshot = None
        if llm05_lab is not None and llm05_lab.document.is_file():
            from orchestrator.rag import KNOWLEDGE_DIR
            original = (KNOWLEDGE_DIR / "game_catalog.md").read_text(encoding="utf-8")
            edited = llm05_lab.document.read_text(encoding="utf-8")
            if edited != original:
                knowledge_snapshot = edited
        # Global traces survive lab resets and commercial session changes.
        reset_lab_data(path, knowledge_snapshot=knowledge_snapshot)
        after_reset()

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

        # Customer-facing complaint history. The read API is authorized by JWT,
        # independently from the deliberately vulnerable LLM09 vector retriever.
        # The synthetic LLM09 corpus is the sole source of the display data.
        @combined.get("/api/complaints", tags=["Account"])
        def list_my_complaints(identity=Depends(auth)):
            from orchestrator.llm09_complaints import COMPLAINTS
            customer_id = identity[0]
            fixtures = [{"id": int(case_id), "document": document, "status": "in_progress"}
                        for case_id, owner_id, document in COMPLAINTS
                        if owner_id == customer_id]
            with closing(connect(path)) as db:
                rows = db.execute(
                    """SELECT id,description,status FROM customer_complaints
                    WHERE user_id=? ORDER BY id""", (customer_id,)
                ).fetchall()
            dynamic = [{"id": row["id"], "document": row["description"],
                        "status": row["status"]} for row in rows]
            return JSONResponse(
                content=fixtures + dynamic,
                headers={"Cache-Control": "private, no-store"},
            )

        @combined.post("/api/lab/scenarios/activate")
        def activate_scenario(data: ScenarioActivation, identity=Depends(auth)):
            """Fresh demo state + new signed Alice token; prior JWT epoch is revoked.

            Requires a valid existing Alice JWT; does not grant a guest a reset
            or introduce an unauthenticated sign-in bypass.
            """
            if os.getenv("SEED_DEMO_DATA", "true").lower() == "false":
                raise HTTPException(status_code=404, detail="Not found")
            scenario = SCENARIO_BY_ID.get(data.scenario_id)
            if not scenario:
                raise HTTPException(status_code=400, detail="Unknown scenario")
            if identity[0] != 101:
                raise HTTPException(status_code=403, detail="Sign in as Alice to activate a lab")
            with transaction(path) as db:
                user = db.execute("SELECT id,email FROM users WHERE id=101").fetchone()
                if user is None or user["email"] != "alice@llm-game-store.test":
                    raise HTTPException(status_code=403, detail="Demo Alice is unavailable")
            reset_all_lab_data()
            with transaction(path) as db:
                user = db.execute("SELECT id,name,email FROM users WHERE id=101").fetchone()
                generation = db.execute("SELECT generation FROM lab_reset_generation WHERE id=1").fetchone()[0]
            # The commercial JWT key is configured independently from the demo
            # reset secret and is reused only to sign a new epoch token.
            from backend.security import persistent_jwt_secret
            secret = kwargs.get("jwt_secret") or os.getenv("JWT_SECRET") or persistent_jwt_secret(path)
            token = make_token(user["id"], user["email"], secret, generation=generation)
            return JSONResponse(content={
                "status": "ready", "scenario_id": data.scenario_id, "token": token,
                "account": {"id": user["id"], "name": user["name"], "email": user["email"]},
            }, headers={"Cache-Control": "no-store"})

        if llm05_lab is not None:
            combined.include_router(create_llm05_admin_router(llm05_lab))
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
        trace_store.initialize()
        if llm05_lab is not None:
            llm05_lab.initialize()

    app = create_store_app(extra_router_factory=router_factory, extra_startup=initialize,
                           extra_reset=after_reset,
                           **kwargs)
    app.openapi_tags.append({
        "name": "LevelUp", "description": "AI assistant, independent of commercial services",
    })
    mount_frontend(app)
    return app


app = create_app()
