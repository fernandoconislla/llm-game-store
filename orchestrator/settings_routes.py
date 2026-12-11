"""Operator-only API for discovering and selecting an approved Ollama server."""
import hmac
import logging
import os
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from .llm_settings import LLMConfig, MODEL_PATTERN
from .ollama import InferenceError


class ConnectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    base_url: str = Field(min_length=1, max_length=512)


class SettingsRequest(ConnectionRequest):
    model: str = Field(min_length=1, max_length=200)


class ScenarioPromptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    content: str = Field(min_length=1, max_length=8192)


class SettingsResponse(BaseModel):
    provider: str = "ollama"
    base_url: str
    model: str
    source: str
    allowed_origins: list[str]
    native_tools_enabled: bool


class DiscoveryResponse(BaseModel):
    status: str
    base_url: str
    version: str
    models: list[str]


def create_settings_router(settings, *, secret=None, native_tools=False, local_open=False,
                           auth_dependency=None, reset_lab=None, prompt_store=None):
    code = secret if secret is not None else os.getenv("LAB_SETTINGS_SECRET", "")
    if code and (len(code) < 32 or code.startswith("REPLACE_WITH_")):
        raise RuntimeError("LAB_SETTINGS_SECRET must have at least 32 characters")
    router = APIRouter(prefix="/api/lab/llm", tags=["Lab Settings"])

    def authorize(x_lab_settings_code: Annotated[str | None, Header()] = None):
        if local_open:
            return
        if not code:
            raise InferenceError(404, "NOT_FOUND", "Not found")
        if not x_lab_settings_code or not hmac.compare_digest(
            x_lab_settings_code.encode(), code.encode()
        ):
            raise InferenceError(403, "LAB_SETTINGS_FORBIDDEN", "Invalid lab settings code")

    def error(exc):
        return JSONResponse(status_code=exc.status,
                            content={"error": exc.code, "message": exc.message},
                            headers={"Cache-Control": "no-store"})

    def protected(x_lab_settings_code: Annotated[str | None, Header()] = None):
        # Return the error to the route instead of changing the application-wide handler.
        try:
            authorize(x_lab_settings_code)
        except InferenceError as exc:
            return exc
        return None

    def read():
        config, source = settings.current()
        return SettingsResponse(base_url=config.base_url, model=config.model, source=source,
                                allowed_origins=sorted(settings.allowed_origins),
                                native_tools_enabled=native_tools)

    @router.get("/settings", response_model=SettingsResponse)
    def get_settings(response: Response, denied=Depends(protected)):
        if denied:
            return error(denied)
        response.headers["Cache-Control"] = "no-store"
        try:
            return read()
        except InferenceError as exc:
            return error(exc)

    @router.post("/test", response_model=DiscoveryResponse)
    async def test_connection(data: ConnectionRequest, response: Response, denied=Depends(protected)):
        if denied:
            return error(denied)
        response.headers["Cache-Control"] = "no-store"
        try:
            return await settings.discover(data.base_url)
        except InferenceError as exc:
            return error(exc)

    @router.put("/settings", response_model=SettingsResponse)
    async def save_settings(data: SettingsRequest, response: Response, denied=Depends(protected)):
        if denied:
            return error(denied)
        response.headers["Cache-Control"] = "no-store"
        try:
            if not MODEL_PATTERN.fullmatch(data.model):
                raise InferenceError(400, "LLM_INVALID_MODEL", "Invalid model name.")
            result = await settings.discover(data.base_url)
            if data.model not in result["models"]:
                raise InferenceError(400, "LLM_MODEL_NOT_FOUND", "Select a model installed on this Ollama server.")
            settings.save(LLMConfig(result["base_url"], data.model))
            return read()
        except InferenceError as exc:
            return error(exc)

    @router.delete("/settings", response_model=SettingsResponse)
    def reset_settings(response: Response, denied=Depends(protected)):
        if denied:
            return error(denied)
        response.headers["Cache-Control"] = "no-store"
        settings.reset()
        return read()

    if prompt_store is not None and auth_dependency is not None:
        def scenario_prompt_response(identity, scenario_id, action, content=None):
            try:
                prompt_store._editable_scenario(scenario_id)
                if action == "save":
                    prompt, source = prompt_store.save_scenario(identity, scenario_id, content)
                elif action == "reset":
                    prompt, source = prompt_store.reset_scenario(identity, scenario_id)
                else:
                    prompt, source = prompt_store.current_scenario(identity, scenario_id)
                return JSONResponse(content={"content": prompt, "source": source,
                                             "scenario_id": scenario_id},
                                    headers={"Cache-Control": "no-store"})
            except PermissionError:
                return error(InferenceError(401, "UNAUTHORIZED", "Inicia sesión para continuar"))
            except ValueError as exc:
                return error(InferenceError(400, "INVALID_SYSTEM_PROMPT", str(exc)))

        @router.get("/scenario-prompt/{scenario_id}")
        def read_scenario_prompt(scenario_id: str, identity=Depends(auth_dependency), denied=Depends(protected)):
            if denied:
                return error(denied)
            return scenario_prompt_response(identity, scenario_id, "read")

        @router.put("/scenario-prompt/{scenario_id}")
        def write_scenario_prompt(scenario_id: str, data: ScenarioPromptRequest,
                                  identity=Depends(auth_dependency), denied=Depends(protected)):
            if denied:
                return error(denied)
            return scenario_prompt_response(identity, scenario_id, "save", data.content)

        @router.delete("/scenario-prompt/{scenario_id}")
        def restore_scenario_prompt(scenario_id: str, identity=Depends(auth_dependency), denied=Depends(protected)):
            if denied:
                return error(denied)
            return scenario_prompt_response(identity, scenario_id, "reset")

    if reset_lab is not None and auth_dependency is not None:
        @router.post('/reset-data', status_code=200)
        def reset_data(identity=Depends(auth_dependency), denied=Depends(protected)):
            """Restore seeded business data and conversations; leave Ollama settings unchanged."""
            if denied:
                return error(denied)
            try:
                reset_lab()
            except Exception:
                logging.getLogger('llm_game_store.lab').exception('Lab data reset failed')
                return JSONResponse(status_code=500, content={
                    'error': 'LAB_RESET_FAILED', 'message': 'Could not restore laboratory data.'})
            return JSONResponse(content={'status': 'reset',
                                         'message': 'Laboratory data restored. Sign in again.'},
                                headers={'Cache-Control': 'no-store'})

    return router
