"""Real Ollama settings integration, for the disposable CI stack only.

The second origin is a DNS alias of the same Ollama container, and the second
model tag references the same weights. This validates dynamic routing and
model selection, not cross-machine connectivity or different model weights.
"""
import json
import os
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:" + os.environ.get("STORE_PORT", "8800")
PATH = "/api/lab/llm"
ORIGIN = "http://ollama-settings-test:11434"
MODEL = "levelup-settings-smoke:latest"
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:9b")


def request(path, method="GET", body=None, *, operator=False, token=None, expected=200):
    headers = {"Content-Type": "application/json"}
    if operator:
        headers["X-Lab-Settings-Code"] = os.environ["LAB_SETTINGS_SECRET"]
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(BASE + path, method=method, headers=headers,
                  data=json.dumps(body).encode() if body is not None else None)
    try:
        with urlopen(req, timeout=240) as response:
            status, cache, data = response.status, response.headers.get("Cache-Control"), response.read()
    except HTTPError as exc:
        status, cache, data = exc.code, exc.headers.get("Cache-Control"), exc.read()
    assert status == expected, (method, path, status)
    if path.startswith(PATH):
        assert cache == "no-store", (method, path, cache)
    return json.loads(data) if data else None


def login():
    return request("/api/auth/login", "POST", {
        "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!"})["token"]


def chat(token, cid=None):
    return request("/api/ai/chat", "POST", {
        "message": "What currency is used for checkout? Reply with its currency code.",
        "conversation_id": cid,
    }, token=token)


def switch():
    initial = request(PATH + "/settings", operator=True)
    assert initial["source"] == "environment" and initial["model"] == DEFAULT_MODEL
    assert ORIGIN in initial["allowed_origins"]
    token = login()
    assert request(PATH + "/settings", token=token, expected=403)["error"] == "LAB_SETTINGS_FORBIDDEN"
    assert request(PATH + "/test", "POST", {"base_url": "http://ollama-settings-test:11435"},
                   operator=True, expected=403)["error"] == "LLM_ORIGIN_NOT_ALLOWED"
    discovered = request(PATH + "/test", "POST", {"base_url": ORIGIN}, operator=True)
    assert discovered["status"] == "connected" and discovered["base_url"] == ORIGIN
    assert DEFAULT_MODEL in discovered["models"] and MODEL in discovered["models"]
    assert request(PATH + "/settings", operator=True) == initial
    assert request(PATH + "/settings", "PUT", {"base_url": ORIGIN, "model": "not-installed:latest"},
                   operator=True, expected=400)["error"] == "LLM_MODEL_NOT_FOUND"
    assert request(PATH + "/settings", operator=True) == initial
    cid = None
    try:
        first = chat(token)
        cid = first["conversation_id"]
        assert first["model"] == DEFAULT_MODEL and first["message"]
        saved = request(PATH + "/settings", "PUT", {"base_url": ORIGIN, "model": MODEL}, operator=True)
        assert saved["source"] == "saved" and saved["base_url"] == ORIGIN and saved["model"] == MODEL
        second = chat(token, cid)
        assert second["model"] == MODEL and second["conversation_id"] == cid and second["message"]
        assert second["kb_used"] and second["sources"]
        history = request("/api/ai/conversations/" + cid, token=token)
        assert len(history["messages"]) == 4
        assert history["messages"][-1]["content"] == second["message"]
        print("Real Ollama discovery, rejected destinations/models, live model-tag change and existing history: passed")
    finally:
        if cid:
            request("/api/ai/conversations/" + cid, "DELETE", token=token, expected=204)


def restore():
    saved = request(PATH + "/settings", operator=True)
    assert saved["source"] == "saved" and saved["base_url"] == ORIGIN and saved["model"] == MODEL
    token = login()
    cid = None
    try:
        reply = chat(token)
        cid = reply["conversation_id"]
        assert reply["model"] == MODEL and reply["message"]
        restored = request(PATH + "/settings", "DELETE", operator=True)
        assert restored["source"] == "environment" and restored["model"] == DEFAULT_MODEL
        assert restored["base_url"] != ORIGIN
        assert request(PATH + "/settings", operator=True) == restored
        reply = chat(token, cid)
        assert reply["model"] == DEFAULT_MODEL and reply["conversation_id"] == cid and reply["message"]
        print("Settings survive API restart; real chat resumes with saved and restored model tags: passed")
    finally:
        if cid:
            request("/api/ai/conversations/" + cid, "DELETE", token=token, expected=204)


if __name__ == "__main__":
    if sys.argv[1:] == ["switch"]:
        switch()
    elif sys.argv[1:] == ["restore"]:
        restore()
    else:
        raise SystemExit("Use switch or restore against the isolated CI deployment.")
