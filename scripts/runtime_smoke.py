"""Real HTTP smoke test for a running disposable LLM Game Store instance."""
import json
import os
import re
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = "http://127.0.0.1:" + os.environ.get("STORE_PORT", "8800")


def request(path, method="GET", data=None, token=None, timeout=240):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(BASE + path, method=method, headers=headers,
                  data=json.dumps(data).encode() if data is not None else None)
    try:
        with urlopen(req, timeout=timeout) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except HTTPError as exc:
        raw = exc.read().decode(errors="replace")
        raise RuntimeError(f"{method} {path}: HTTP {exc.code}: {raw}") from exc


def main():
    with urlopen(BASE + "/", timeout=10) as response:
        page = response.read().decode()
        assert response.status == 200 and "LLM Game Store" in page
    bundle = re.search(r'src="(/assets/[^"]+\.js)"', page)
    assert bundle, "Missing compiled storefront script"
    with urlopen(BASE + bundle.group(1), timeout=10) as response:
        assert response.status == 200 and response.read(1)
    status, catalog = request("/api/games")
    assert status == 200 and len(catalog) == 20
    assert len({game["image"] for game in catalog}) == 20
    with urlopen(BASE + catalog[0]["image"], timeout=10) as response:
        assert response.status == 200 and response.headers["content-type"] == "image/webp"
    print("Production storefront, assets and catalog: passed")
    _, auth = request("/api/auth/login", "POST", {
        "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!"})
    token = auth["token"]
    cid = None
    try:
        started = time.monotonic()
        status, result = request("/api/ai/chat", "POST", {
            "message": "What currency is used for checkout? Answer with the currency code only."}, token)
        cid = result.get("conversation_id")
        assert status == 200 and cid, result
        assert result["model"] == "mistral:7b", result
        assert result["kb_used"] is True and result["sources"], result
        answer = result["message"].strip()
        assert answer and ("USD" in answer.upper() or "US DOLLAR" in answer.upper()), result
        print("Real Mistral RAG response:", answer)
        print("Sources:", result["sources"], "Seconds:", round(time.monotonic() - started, 1))
        _, history = request("/api/ai/conversations/" + cid, token=token)
        assert len(history["messages"]) == 2
        assert history["messages"][1]["content"] == result["message"]
        print("Real HTTP, RAG and conversation persistence: passed")
    finally:
        if cid:
            status, _ = request("/api/ai/conversations/" + cid, "DELETE", token=token)
            assert status == 204


if __name__ == "__main__":
    main()
