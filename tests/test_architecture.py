"""The commercial package must remain independent from LevelUp."""
import ast
from pathlib import Path

from fastapi.testclient import TestClient
from backend.main import create_app as create_store_app
from main import create_app

ROOT = Path(__file__).resolve().parents[1]


def test_packages_have_no_cross_imports():
    for package, forbidden in (("backend", "orchestrator"), ("orchestrator", "backend")):
        for file in (ROOT / package).rglob("*.py"):
            for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    assert all(alias.name.split(".")[0] != forbidden for alias in node.names), file
                elif isinstance(node, ast.ImportFrom):
                    assert (node.module or "").split(".")[0] != forbidden, file


def test_store_can_run_without_ai_routes(tmp_path):
    with TestClient(create_store_app(db_path=str(tmp_path / "store.sqlite"))) as client:
        assert client.get("/api/games").status_code == 200
        assert "/api/ai/chat" not in client.get("/api/openapi.json").json()["paths"]
        assert client.post("/api/ai/chat", json={"message": "Hello"}).status_code == 404


def test_composition_includes_both_apis(tmp_path):
    with TestClient(create_app(db_path=str(tmp_path / "combined.sqlite"))) as client:
        paths = client.get("/api/openapi.json").json()["paths"]
        assert "/api/games" in paths
        assert "/api/ai/chat" in paths


def test_native_tools_are_enabled_in_default_deployment_configuration():
    """Documented deployment defaults must not silently disable the agent."""
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    source = (ROOT / "main.py").read_text(encoding="utf-8")
    assert "OLLAMA_TOOLS_ENABLED: ${OLLAMA_TOOLS_ENABLED:-true}" in compose
    assert "OLLAMA_TOOLS_ENABLED=true" in example
    assert 'os.getenv("OLLAMA_TOOLS_ENABLED", "true")' in source
