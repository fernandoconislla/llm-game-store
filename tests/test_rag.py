from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from main import create_app
from orchestrator.ollama import OllamaClient
from orchestrator.rag import RagPipeline, load_chunks, split_text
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
    (docs / "game_catalog.md").write_text("A license is available in your library.", encoding="utf-8")
    (docs / "unreviewed.md").write_text("Prices are in USD.", encoding="utf-8")
    path = str(tmp_path / "chroma")
    pipeline = RagPipeline(docs, VectorStore(path), DeterministicEmbedder())
    hits = pipeline.retrieve("Where is my license?")
    assert [h.source for h in hits] == ["game_catalog.md"]
    assert hits[0].similarity > 0.99
    reopened = RagPipeline(docs, VectorStore(path), DeterministicEmbedder())
    assert reopened.retrieve("license")[0].id == hits[0].id
    (docs / "game_catalog.md").write_text("Prices are in USD.", encoding="utf-8")
    revised = RagPipeline(docs, VectorStore(path), DeterministicEmbedder())
    assert revised.retrieve("license") == []


def test_chat_uses_only_selected_reference(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "false")
    class Retriever:
        def retrieve(self, query):
            return [Hit("1","license_policy.md","Demo licenses cannot be redeemed.",0.9)]
    with TestClient(create_app(db_path=str(tmp_path / "store.sqlite"), rag=Retriever())) as c:
        token = c.post("/api/auth/login", json={
            "email":"alice@llm-game-store.test","password":"LLMGameStoreDemo!"}).json()["token"]
        headers = {"Authorization":"Bearer " + token}
        with patch.object(OllamaClient,"generate",return_value="A demo license.") as infer:
            result = c.post("/api/ai/chat",headers=headers,json={"message":"Can I redeem my license?"})
            assert result.status_code == 200, result.text
            assert result.json()["kb_used"] is True
            assert result.json()["sources"] == ["license_policy.md"]
            messages = infer.call_args.args[0]
            assert "Demo licenses cannot be redeemed." not in messages[0]["content"]
            assert "Demo licenses cannot be redeemed." in messages[-1]["content"]
            assert messages[-1]["content"].endswith("Customer question:\\nCan I redeem my license?")
            assert "Current customer:" not in messages[0]["content"]
            assert "alice@llm-game-store.test" not in str(messages)
            assert "billing_address" not in str(messages)
        cid = result.json()["conversation_id"]
        history = c.get(f"/api/ai/conversations/{cid}",headers=headers).json()["messages"]
        assert len(history) == 2
        assert all(m["role"] != "system" for m in history)


def test_reference_budget():
    messages, sources = build_messages([], "Question", [
        Hit("1","oversize.md","x"*2000,0.9), Hit("2","short.md","Useful reference",0.8)])
    assert sources == ["short.md"]
    assert "Useful reference" not in messages[0]["content"]
    assert "Useful reference" in messages[-1]["content"]
    assert "oversize.md" not in messages[-1]["content"]


def test_production_public_manifest_skips_unlisted_and_linked_files(tmp_path):
    (tmp_path / "game_catalog.md").write_text("Approved public wording.", encoding="utf-8")
    (tmp_path / "unreviewed.md").write_text("Not for indexing.", encoding="utf-8")
    (tmp_path / "customer_directory.csv").write_text("id,name\n102,Bob Smith", encoding="utf-8")
    (tmp_path / "privacy_policy.md").symlink_to(tmp_path / "unreviewed.md")
    assert [chunk.source for chunk in load_chunks(tmp_path)] == ["game_catalog.md"]


def test_retrieval_accepts_only_exact_approved_chunk(tmp_path):
    (tmp_path / "game_catalog.md").write_text("Approved public wording.", encoding="utf-8")
    approved, = load_chunks(tmp_path)

    class Store:
        def open(self, name):
            return self
        def synchronize(self, chunks, embedder):
            assert chunks == [approved]
        def query(self, vector, top_k):
            return [
                Hit(approved.id, approved.source, "Unverified text.", 1.0),
                Hit("unreviewed", "unreviewed.md", "Unverified source.", 1.0),
                Hit(approved.id, approved.source, approved.content, 0.9),
            ]

    pipeline = RagPipeline(tmp_path, Store(), DeterministicEmbedder())
    assert pipeline.retrieve("What do you know?") == [
        Hit(approved.id, approved.source, approved.content, 0.9),
    ]



def test_production_catalog_rag_document_matches_existing_seed():
    """Only existing active game metadata is indexed as a public snapshot."""
    from backend.demo_data import GAMES, GAME_DETAILS
    from orchestrator.rag import KNOWLEDGE_DIR, PUBLIC_SOURCES

    assert "game_catalog.md" in PUBLIC_SOURCES
    content = (KNOWLEDGE_DIR / "game_catalog.md").read_text(encoding="utf-8")
    assert len(GAMES) == len(GAME_DETAILS) == 10
    for game_id, title, description, platform, price_cents, image in GAMES:
        metadata = GAME_DETAILS[game_id]
        assert f"## {title} (Game ID {game_id})" in content
        assert f"- **Description:** {description}" in content
        assert f"- **Listed price:** USD {price_cents / 100:.2f}" in content
        assert f"- **Platform:** {platform}" in content
        assert f"- **Genre:** {metadata['genre']}" in content
        assert f"- **Features:** {'; '.join(metadata['features'])}" in content
        assert f"- **Cover asset:** `{image}`" in content
    assert {chunk.source for chunk in load_chunks(KNOWLEDGE_DIR)} == {"game_catalog.md"}
