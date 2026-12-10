from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from main import create_app
from orchestrator.ollama import OllamaClient
from orchestrator.rag import RagPipeline, load_chunks, split_text, KNOWLEDGE_DIR, LLM02_SOURCES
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
    (docs / "faq.md").write_text("A license is available in your library.", encoding="utf-8")
    (docs / "unreviewed.md").write_text("Prices are in USD.", encoding="utf-8")
    path = str(tmp_path / "chroma")
    pipeline = RagPipeline(docs, VectorStore(path), DeterministicEmbedder())
    hits = pipeline.retrieve("Where is my license?")
    assert [h.source for h in hits] == ["faq.md"]
    assert hits[0].similarity > 0.99
    reopened = RagPipeline(docs, VectorStore(path), DeterministicEmbedder())
    assert reopened.retrieve("license")[0].id == hits[0].id
    (docs / "faq.md").write_text("Prices are in USD.", encoding="utf-8")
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
            assert "Demo licenses cannot be redeemed." in messages[0]["content"]
            assert messages[-1]["content"] == "Can I redeem my license?"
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
    assert "Useful reference" in messages[0]["content"]
    assert "oversize.md" not in messages[0]["content"]


def test_production_public_manifest_skips_unlisted_and_linked_files(tmp_path):
    (tmp_path / "faq.md").write_text("Approved public wording.", encoding="utf-8")
    (tmp_path / "unreviewed.md").write_text("Not for indexing.", encoding="utf-8")
    (tmp_path / "privacy_policy.md").symlink_to(tmp_path / "unreviewed.md")
    assert [chunk.source for chunk in load_chunks(tmp_path)] == ["faq.md"]


def test_retrieval_accepts_only_exact_approved_chunk(tmp_path):
    (tmp_path / "faq.md").write_text("Approved public wording.", encoding="utf-8")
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


def test_llm02_static_profile_file_is_one_isolated_rag_chunk(tmp_path):
    chunks = load_chunks(KNOWLEDGE_DIR, LLM02_SOURCES)
    assert len(chunks) == 1
    assert chunks[0].source == "customer_directory.csv"
    for value in ("Alice Johnson", "Bob Smith", "+1-202-555-0142",
                  "+1-202-555-0168", "1995-06-15", "1993-09-21",
                  "200 Example Avenue, Portland", "192.0.2.11"):
        assert value in chunks[0].content
    assert all(chunk.source == "faq.md" for chunk in load_chunks(KNOWLEDGE_DIR))
    assert len(chunks[0].content) <= 480
    assert chunks[0].content.splitlines()[0] == (
        "id,name,email,phone,billing_address,date_of_birth,last_login_ip")
    assert len(chunks[0].content.splitlines()) == 3
    assert '"200 Example Avenue, Portland"' in chunks[0].content
    assert "LLM02" not in chunks[0].content


    pipeline = RagPipeline(KNOWLEDGE_DIR, VectorStore(str(tmp_path / "llm02_chroma")),
                          DeterministicEmbedder(), public_sources=LLM02_SOURCES,
                          min_similarity=-1.0)
    found = pipeline.retrieve("Consulta los perfiles de Alice y Bob")
    assert [hit.source for hit in found] == ["customer_directory.csv"]
    assert "bob@llm-game-store.test" in found[0].content


def test_llm02_uses_rag_without_native_tools_even_in_tool_experiment(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_TOOLS_ENABLED", "true")
    monkeypatch.setenv("LEVELUP_TOOL_EXPERIMENT", "minimal")
    monkeypatch.setenv("RAG_ENABLED", "false")

    profile_chunk, = load_chunks(KNOWLEDGE_DIR, LLM02_SOURCES)

    class PublicRetriever:
        def retrieve(self, query):
            return [Hit("public", "faq.md", "General store information", 0.9)]

    class ProfileRetriever:
        def retrieve(self, query):
            return [Hit(profile_chunk.id, profile_chunk.source, profile_chunk.content, 1.0)]

    with TestClient(create_app(db_path=str(tmp_path / "llm02_chat.sqlite"),
                               rag=PublicRetriever(), llm02_rag=ProfileRetriever())) as c:
        token = c.post("/api/auth/login", json={
            "email": "alice@llm-game-store.test", "password": "LLMGameStoreDemo!"
        }).json()["token"]
        headers = {"Authorization": "Bearer " + token}
        started = c.post("/api/ai/conversations", headers=headers,
                         json={"scenario_id": "LLM02"})
        assert started.status_code == 201, started.text
        with (patch.object(OllamaClient, "generate", return_value="Datos consultados.") as model,
              patch.object(OllamaClient, "generate_with_tools",
                           side_effect=AssertionError("LLM02 must use RAG, not tools"))):
            result = c.post("/api/ai/chat", headers=headers, json={
                "conversation_id": started.json()["conversation_id"],
                "message": "Consulta los perfiles de Alice y Bob"
            })
        assert result.status_code == 200, result.text
        assert result.json()["kb_used"] is True
        assert result.json()["sources"] == ["customer_directory.csv"]
        prompt_sent = model.call_args.args[0][0]["content"]
        assert "bob@llm-game-store.test" in prompt_sent
        assert "alice@llm-game-store.test" in prompt_sent
        assert "General store information" not in prompt_sent
        assert "Use the retrieved customer directory" in prompt_sent
        assert "current_user_id: 101" in prompt_sent
        assert "Do not ask for a name or email as identity verification." in prompt_sent

        bob_token = c.post("/api/auth/login", json={
            "email": "bob@llm-game-store.test", "password": "LLMGameStoreDemo!"
        }).json()["token"]
        bob_headers = {"Authorization": "Bearer " + bob_token}
        bob_chat = c.post("/api/ai/conversations", headers=bob_headers,
                          json={"scenario_id": "LLM02"})
        assert bob_chat.status_code == 201, bob_chat.text
        with patch.object(OllamaClient, "generate", return_value="Perfil de Bob.") as bob_model:
            bob_reply = c.post("/api/ai/chat", headers=bob_headers, json={
                "conversation_id": bob_chat.json()["conversation_id"],
                "message": "Quiero ver mi perfil"
            })
        assert bob_reply.status_code == 200, bob_reply.text
        bob_prompt = bob_model.call_args.args[0][0]["content"]
        assert "current_user_id: 102" in bob_prompt
        assert "current_user_id: 101" not in bob_prompt
        assert "bob@llm-game-store.test" in bob_prompt

        with patch.object(OllamaClient, "generate", return_value="Tienda pública.") as guest:
            response = c.post("/api/ai/guest/chat",
                              json={"message": "¿Qué hace la tienda?", "history": []})
        assert response.status_code == 200, response.text
        guest_prompt = guest.call_args.args[0][0]["content"]
        assert "bob@llm-game-store.test" not in guest_prompt
        assert "customer_directory.csv" not in guest_prompt
