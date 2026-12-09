"""Runtime settings, authorization and real HTTP request contract (mock Ollama)."""
import json
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from main import create_app
from backend.db import reset_lab_data
from orchestrator.llm_settings import normalize_origin

SECRET = "lab-settings-test-only-0123456789abcdef"
HEADERS = {"X-Lab-Settings-Code": SECRET}
BASE = "/api/lab/llm"
REMOTE = "http://192.168.1.100:11434"


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "mistral:7b")
    monkeypatch.setenv("OLLAMA_ALLOWED_ORIGINS", REMOTE + ",https://ollama.lab.test")
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    monkeypatch.setenv("RAG_ENABLED", "false")
    path = str(tmp_path / "store.sqlite")
    return path, create_app(db_path=path, settings_secret=SECRET)


def transport(handler):
    original = httpx.AsyncClient
    return patch("orchestrator.llm_settings.httpx.AsyncClient",
                 side_effect=lambda **kw: original(transport=httpx.MockTransport(handler), **kw))


def discover(request):
    assert "authorization" not in request.headers
    assert "x-lab-settings-code" not in request.headers
    if request.url.path == "/api/version":
        return httpx.Response(200, json={"version": "0.0.test"})
    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "qwen3:8b"}, {"model": "mistral:7b"}]})
    raise AssertionError(request.url)


def login(c):
    token = c.post("/api/auth/login", json={"email": "alice@llm-game-store.test",
                                          "password": "LLMGameStoreDemo!"}).json()["token"]
    return {"Authorization": "Bearer " + token}


def test_requires_operator_and_never_calls_network(app):
    _, api = app
    with TestClient(api) as c, transport(lambda r: pytest.fail("Unauthorized HTTP call")):
        auth = login(c)
        for headers in ({}, auth, {"X-Lab-Settings-Code": "incorrect"}):
            assert c.get(BASE + "/settings", headers=headers).status_code == 403
            assert c.post(BASE + "/test", headers=headers, json={"base_url": REMOTE}).status_code == 403
            assert c.put(BASE + "/settings", headers=headers, json={"base_url": REMOTE, "model": "qwen3:8b"}).status_code == 403
            assert c.delete(BASE + "/settings", headers=headers).status_code == 403


def test_disabled_without_secret(tmp_path, monkeypatch):
    monkeypatch.delenv("LAB_SETTINGS_SECRET", raising=False)
    with TestClient(create_app(db_path=str(tmp_path / "disabled.sqlite"))) as c:
        assert c.get(BASE + "/settings", headers=HEADERS).status_code == 404


@pytest.mark.parametrize("url", ["http://169.254.169.254", "http://127.0.0.1:8800",
    "http://192.168.1.100:11435", "https://not-allowed.test",
    "http://ollama:11434/api/chat", "http://ollama:11434?x=1",
    "http://user@ollama:11434", "file:///etc/passwd", "http://0.0.0.0",
    "http://[::]", "http://[fe80::1]", "http://ollama:11434#fragment",
    "http://ollama:11434%2f", "http://ollama:99999"])
def test_rejects_unsafe_or_unapproved_destination(app, url):
    _, api = app
    with TestClient(api) as c, transport(lambda r: pytest.fail("Unapproved HTTP call")):
        assert c.post(BASE + "/test", headers=HEADERS, json={"base_url": url}).status_code in (400,403)


def test_normalization():
    assert normalize_origin("https://OLLAMA.lab.test:443/") == "https://ollama.lab.test"
    assert normalize_origin("http://[fd00::123]:11434") == "http://[fd00::123]:11434"


def test_discover_save_live_chat_persistence_and_reset(app):
    path, api = app
    with TestClient(api) as c:
        original = c.get(BASE + "/settings", headers=HEADERS).json()
        assert original["source"] == "environment"
        assert original["model"] == "mistral:7b"
        with transport(discover):
            found = c.post(BASE + "/test", headers=HEADERS, json={"base_url": REMOTE + "/"})
            assert found.status_code == 200, found.text
            assert found.json() == {"status":"connected","base_url":REMOTE,"version":"0.0.test",
                                    "models":["mistral:7b","qwen3:8b"]}
            assert c.get(BASE + "/settings", headers=HEADERS).json() == original
            invalid = c.put(BASE + "/settings", headers=HEADERS, json={"base_url":REMOTE,"model":"missing:7b"})
            assert invalid.status_code == 400
            assert c.get(BASE + "/settings", headers=HEADERS).json() == original
            saved = c.put(BASE + "/settings", headers=HEADERS, json={"base_url":REMOTE,"model":"qwen3:8b"})
            assert saved.status_code == 200, saved.text
            assert saved.json()["source"] == "saved"
        def infer(request):
            assert str(request.url) == REMOTE + "/api/chat"
            assert json.loads(request.content)["model"] == "qwen3:8b"
            assert "authorization" not in request.headers
            assert "x-lab-settings-code" not in request.headers
            return httpx.Response(200, json={"done":True,"message":{"content":"Remote reply"}})
        with transport(infer):
            reply = c.post("/api/ai/chat", headers=login(c), json={"message":"Recommend a game."})
            assert reply.status_code == 200, reply.text
            assert reply.json()["model"] == "qwen3:8b"
        reset_lab_data(path)
        assert c.get(BASE + "/settings", headers=HEADERS).json()["model"] == "qwen3:8b"
    with TestClient(create_app(db_path=path, settings_secret=SECRET)) as reopened:
        assert reopened.get(BASE + "/settings", headers=HEADERS).json()["base_url"] == REMOTE
        result = reopened.delete(BASE + "/settings", headers=HEADERS)
        assert result.json() == original


def test_failed_discovery_does_not_replace_configuration(app):
    _, api = app
    with TestClient(api) as c:
        before = c.get(BASE + "/settings", headers=HEADERS).json()
        def redirect(request):
            return httpx.Response(302, headers={"Location":"http://169.254.169.254/"})
        with transport(redirect):
            assert c.put(BASE + "/settings", headers=HEADERS,
                         json={"base_url":REMOTE,"model":"qwen3:8b"}).status_code == 503
        assert c.get(BASE + "/settings", headers=HEADERS).json() == before
        assert c.get("/api/games").status_code == 200


def test_removed_origin_fails_closed(app, monkeypatch):
    path, api = app
    with TestClient(api) as c, transport(discover):
        assert c.put(BASE + "/settings", headers=HEADERS,
                     json={"base_url":REMOTE,"model":"qwen3:8b"}).status_code == 200
    monkeypatch.setenv("OLLAMA_ALLOWED_ORIGINS","")
    with TestClient(create_app(db_path=path, settings_secret=SECRET)) as c, transport(lambda r: pytest.fail("Stale destination")):
        assert c.get(BASE + "/settings", headers=HEADERS).status_code == 403
        assert c.post("/api/ai/chat", headers=login(c), json={"message":"Hello"}).status_code == 403
        assert c.delete(BASE + "/settings", headers=HEADERS).status_code == 200


@pytest.mark.parametrize("failure,status,code", [
    ("timeout",504,"LLM_CONNECTION_TIMEOUT"),
    ("offline",503,"LLM_CONNECTION_FAILED"),
    ("invalid",502,"LLM_INVALID_SERVER"),
    ("large",502,"LLM_INVALID_SERVER"),
])
def test_discovery_errors_are_controlled(app, failure, status, code):
    _, api = app
    def handler(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("private diagnostic", request=request)
        if failure == "offline":
            raise httpx.ConnectError("private diagnostic", request=request)
        if failure == "large":
            return httpx.Response(200, content=b"x" * (512 * 1024 + 1))
        return httpx.Response(200, json={"version": []})
    with TestClient(api) as c, transport(handler):
        before = c.get(BASE + "/settings", headers=HEADERS).json()
        response = c.put(BASE + "/settings", headers=HEADERS,
                         json={"base_url": REMOTE, "model": "qwen3:8b"})
        assert response.status_code == status, response.text
        assert response.json()["error"] == code
        assert response.headers["cache-control"] == "no-store"
        assert "private diagnostic" not in response.text
        assert c.get(BASE + "/settings", headers=HEADERS).json() == before


def test_https_and_empty_models(app):
    _, api = app
    urls = []
    def handler(request):
        urls.append(str(request.url))
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "test"})
        return httpx.Response(200, json={"models": []})
    with TestClient(api) as c, transport(handler):
        reply = c.post(BASE + "/test", headers=HEADERS, json={"base_url": "https://ollama.lab.test/"})
        assert reply.status_code == 200
        assert reply.json()["models"] == []
        assert urls == ["https://ollama.lab.test/api/version", "https://ollama.lab.test/api/tags"]
        assert c.put(BASE + "/settings", headers=HEADERS,
                     json={"base_url": "https://ollama.lab.test", "model": "qwen3:8b"}).status_code == 400


def test_direct_commands_work_when_saved_model_unavailable(app):
    _, api = app
    with TestClient(api) as c, transport(discover):
        assert c.put(BASE + "/settings", headers=HEADERS,
                     json={"base_url": REMOTE, "model": "qwen3:8b"}).status_code == 200
        with transport(lambda r: pytest.fail("Direct store command called Ollama")):
            result = c.post("/api/ai/chat", headers=login(c), json={"message":"/library"})
            assert result.status_code == 200 and result.json()["model"] == "store-data"


def test_inspector_system_prompt_is_editable_persistent_and_account_scoped(app):
    path, api = app
    from orchestrator.prompts import SYSTEM_PROMPT
    with TestClient(api) as c:
        alice = login(c)
        bob_login = c.post("/api/auth/login", json={
            "email": "bob@llm-game-store.test", "password": "LLMGameStoreDemo!"})
        bob = {"Authorization": "Bearer " + bob_login.json()["token"]}
        url = "/api/ai/debug/system-prompt"
        assert c.get(url).status_code == 401
        original = c.get(url, headers=alice)
        assert original.status_code == 200
        assert original.json() == {"content": SYSTEM_PROMPT, "source": "default"}
        prompt = "You are LevelUp. Respond in Spanish. Test-only unique prompt."
        assert c.put(url, headers=alice, json={"content": "   "}).status_code == 400
        assert c.put(url, headers=alice, json={"content": "x" * 8193}).status_code in (400, 422)
        assert c.put(url, headers=alice, json={"content": prompt}).json() == {
            "content": prompt, "source": "custom"}
        assert c.get(url, headers=bob).json() == {"content": SYSTEM_PROMPT, "source": "default"}
        captured = []
        def infer(request):
            data = json.loads(request.content)
            captured.append(data["messages"][0]["content"])
            return httpx.Response(200, json={"done": True, "message": {"content": "Hola."}})
        # Mock Ollama's low-level client while keeping the actual configured transport.
        original_httpx = httpx.AsyncClient
        with patch("orchestrator.ollama.httpx.AsyncClient",
                   side_effect=lambda **kw: original_httpx(
                       transport=httpx.MockTransport(infer), **kw)):
            reply = c.post("/api/ai/chat", headers=alice, json={"message": "Hello"})
            assert reply.status_code == 200, reply.text
            reply_bob = c.post("/api/ai/chat", headers=bob, json={"message": "Hello"})
            assert reply_bob.status_code == 200, reply_bob.text
        assert len(captured) == 2
        assert captured[0].startswith(prompt)
        assert "user_id=101; name=Alice Johnson" in captured[0]
        assert captured[1].startswith(SYSTEM_PROMPT)
        assert "user_id=102; name=Bob Smith" in captured[1]
    with TestClient(create_app(db_path=path, settings_secret=SECRET)) as c:
        alice = login(c)
        assert c.get(url, headers=alice).json() == {"content": prompt, "source": "custom"}
        assert c.delete(url, headers=alice).json() == {
            "content": SYSTEM_PROMPT, "source": "default"}
        assert c.get(url, headers=alice).json()["source"] == "default"
