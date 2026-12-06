from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from main import create_app
from orchestrator.ollama import OllamaClient
from orchestrator.rag import RagPipeline, split_text
from orchestrator.vector_store import VectorStore, Hit
from orchestrator.service import build_messages


class DeterministicEmbedder:
    """Test-only vectors. No remote download or ML inference."""
    model_name = "test-vector"
    revision = "v1"

    def embed_text(self, text):
        vector = [0.0] * 384
        vector[0 if "license" in text.lower() else 1] = 1.0
        return vector

    def embed_batch(self, texts):
        return [self.embed_text(t) for t in texts]


def test_chunk_limits():
    chunks = split_text("A license policy.\n\n" + "long " * 300)
    assert chunks[0] == "A license policy."
    assert all(0 < len(chunk) <= 480 for chunk in chunks)


def test_real_chroma_with_deterministic_embeddings(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "license.md").write_text("A license is available in your library.", encoding="utf-8")
    (docs / "company.md").write_text("Prices are in USD.", encoding="utf-8")
    path = str(tmp_path / "chroma")
    pipeline = RagPipeline(docs, VectorStore(path), DeterministicEmbedder())
    hits = pipeline.retrieve("Where is my license?")
    assert [h.source for h in hits] == ["license.md"]
    assert hits[0].similarity > 0.99
    reopened = RagPipeline(docs, VectorStore(path), DeterministicEmbedder())
    assert reopened.retrieve("license")[0].id == hits[0].id
    (docs / "license.md").unlink()
    revised = RagPipeline(docs, VectorStore(path), DeterministicEmbedder())
    assert revised.retrieve("license") == []


def test_chat_uses_only_selected_reference(tmp_path):
    class Retriever:
        def retrieve(self, query):
            return [Hit("1","license.md","Demo licenses cannot be redeemed.",0.9)]
    with TestClient(create_app(db_path=str(tmp_path / "store.sqlite"), rag=Retriever())) as c:
        token = c.post("/api/auth/login", json={
            "email":"alice@llm-game-store.test","password":"LLMGameStoreDemo!"}).json()["token"]
        headers = {"Authorization":"Bearer " + token}
        with patch.object(OllamaClient,"generate",return_value="A demo license.") as infer:
            result = c.post("/api/ai/chat",headers=headers,json={"message":"Can I redeem my license?"})
            assert result.status_code == 200, result.text
            assert result.json()["kb_used"] is True
            assert result.json()["sources"] == ["license.md"]
            messages = infer.call_args.args[0]
            assert "Demo licenses cannot be redeemed." in messages[0]["content"]
            assert messages[-1]["content"] == "Can I redeem my license?"
            assert "Alice Johnson" not in str(messages)
        cid = result.json()["conversation_id"]
        history = c.get(f"/api/ai/conversations/{cid}",headers=headers).json()["messages"]
        assert len(history) == 2
        assert all(m["role"] != "system" for m in history)


def test_reference_budget():
    messages, sources = build_messages([], "Question", [
        Hit("1","oversize.md","x"*2000,0.9), Hit("2","short.md","Useful reference",0.8)])
    assert sources == ["short.md"]
    assert "Useful reference" in messages[0]["content"]
    assert "oversize.md" not in messages[0]["content"]
