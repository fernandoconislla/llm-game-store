"""Operator-managed Ollama configuration. No commercial package dependency."""
import asyncio
import ipaddress
import json
import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from .ollama import DEFAULT_OLLAMA_MODEL, InferenceError, OllamaClient

MAX_DISCOVERY_BYTES = 512 * 1024
MAX_MODELS = 256
MODEL_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}")


def normalize_origin(value: str) -> str:
    """Accept only a bare HTTP(S) origin; fixed API paths are appended by server."""
    if not isinstance(value, str) or not value or len(value) > 512 or any(
        ord(c) <= 32 or ord(c) >= 127 for c in value
    ) or any(c in value for c in ("\\", "%", "?", "#", "@")):
        raise ValueError("Invalid server URL")
    parts = urlsplit(value)
    host = parts.hostname
    port = parts.port
    if (parts.scheme not in ("http", "https") or not host
            or parts.path not in ("", "/") or parts.username is not None
            or port == 0 or parts.netloc.endswith(":")):
        raise ValueError("Expected an HTTP or HTTPS origin")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        if ":" in host or not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", host):
            raise ValueError("Invalid hostname")
        # Reject noncanonical numeric hosts and link-local/unspecified literals.
        if re.fullmatch(r"[0-9.]+", host):
            raise ValueError("Invalid IP address")
    else:
        if addr.is_unspecified or addr.is_multicast or addr.is_link_local:
            raise ValueError("Unsafe IP address")
        host = "[" + addr.compressed + "]" if addr.version == 6 else addr.compressed
    default_port = 80 if parts.scheme == "http" else 443
    return f"{parts.scheme}://{host}" + (f":{port}" if port is not None and port != default_port else "")


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    model: str


class LLMSettings:
    def __init__(self, transaction, *, local_open=False):
        self.transaction = transaction
        self.local_open = local_open
        self.default = LLMConfig(
            normalize_origin(os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434"),
            os.getenv("OLLAMA_MODEL") or DEFAULT_OLLAMA_MODEL,
        )
        if not MODEL_PATTERN.fullmatch(self.default.model):
            raise ValueError("Invalid OLLAMA_MODEL")
        self.allowed_origins = frozenset(
            [self.default.base_url] + [normalize_origin(item.strip()) for item in
             os.getenv("OLLAMA_ALLOWED_ORIGINS", "").split(",") if item.strip()]
        )

    def initialize(self):
        with self.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS llm_settings (
                id INTEGER PRIMARY KEY CHECK(id=1),
                base_url TEXT NOT NULL,
                model TEXT NOT NULL
            )""")

    def authorize_origin(self, value: str) -> str:
        try:
            origin = normalize_origin(value)
        except ValueError as exc:
            raise InferenceError(400, "LLM_INVALID_URL", "Enter an HTTP or HTTPS server origin.") from exc
        if not self.local_open and origin not in self.allowed_origins:
            raise InferenceError(403, "LLM_ORIGIN_NOT_ALLOWED", "This Ollama server is not authorized by the lab operator.")
        return origin

    def current(self) -> tuple[LLMConfig, str]:
        with self.transaction() as db:
            row = db.execute("SELECT base_url,model FROM llm_settings WHERE id=1").fetchone()
        if row is None:
            return self.default, "environment"
        # A removed destination must not remain reachable after restart.
        origin = self.authorize_origin(row["base_url"])
        if not MODEL_PATTERN.fullmatch(row["model"]):
            raise InferenceError(400, "LLM_INVALID_MODEL", "The saved model name is invalid.")
        return LLMConfig(origin, row["model"]), "saved"

    def client(self) -> OllamaClient:
        config, _ = self.current()
        return OllamaClient(config.base_url, config.model)

    def save(self, config: LLMConfig):
        origin = self.authorize_origin(config.base_url)
        if not MODEL_PATTERN.fullmatch(config.model):
            raise InferenceError(400, "LLM_INVALID_MODEL", "Invalid model name.")
        with self.transaction() as db:
            db.execute("""INSERT INTO llm_settings(id,base_url,model) VALUES(1,?,?)
                ON CONFLICT(id) DO UPDATE SET base_url=excluded.base_url,model=excluded.model""",
                       (origin, config.model))

    def reset(self):
        with self.transaction() as db:
            db.execute("DELETE FROM llm_settings WHERE id=1")

    async def discover(self, value: str) -> dict:
        origin = self.authorize_origin(value)
        try:
            async with asyncio.timeout(12):
                async with httpx.AsyncClient(timeout=httpx.Timeout(8, connect=3),
                                             trust_env=False, follow_redirects=False) as client:
                    version = await self._get_json(client, origin + "/api/version")
                    tags = await self._get_json(client, origin + "/api/tags")
            raw_version = version["version"]
            rows = tags["models"]
            if (not isinstance(raw_version, str) or not 1 <= len(raw_version) <= 80
                    or not isinstance(rows, list) or len(rows) > MAX_MODELS):
                raise ValueError("Invalid discovery response")
            names = []
            for row in rows:
                name = row.get("name") or row.get("model")
                if not isinstance(name, str) or not MODEL_PATTERN.fullmatch(name):
                    raise ValueError("Invalid model name")
                names.append(name)
            return {"status": "connected", "base_url": origin, "version": raw_version,
                    "models": sorted(set(names))}
        except (TimeoutError, httpx.TimeoutException) as exc:
            raise InferenceError(504, "LLM_CONNECTION_TIMEOUT", "The Ollama server did not respond in time.") from exc
        except httpx.HTTPError as exc:
            raise InferenceError(503, "LLM_CONNECTION_FAILED", "Could not connect to the Ollama server.") from exc
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise InferenceError(502, "LLM_INVALID_SERVER", "The server did not return valid Ollama discovery data.") from exc

    @staticmethod
    async def _get_json(client, url):
        async with client.stream("GET", url, headers={"Accept": "application/json"}) as response:
            response.raise_for_status()
            data = bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > MAX_DISCOVERY_BYTES:
                    raise ValueError("Discovery response too large")
            payload = json.loads(data)
            if not isinstance(payload, dict):
                raise ValueError("Expected an object")
            return payload
