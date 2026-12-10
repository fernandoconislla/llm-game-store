"""Read-only knowledge base indexing and dense retrieval."""
import hashlib
import json
import logging
import os
import re
from pathlib import Path

from .embeddings import EmbeddingService
from .ollama import InferenceError
from .vector_store import Chunk, VectorStore

LOGGER = logging.getLogger(__name__)
KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
CHUNK_SIZE = 480
TOP_K = 3
MIN_SIMILARITY = 0.35
MAX_DOCUMENT_BYTES = 128 * 1024
PUBLIC_SOURCES = frozenset({
    "faq.md",
})
# Synthetic customer records deliberately exposed only to the isolated LLM02 lab RAG.
# Never place this source in PUBLIC_SOURCES (guest/general chat).
LLM02_SOURCES = frozenset({
    "customer_directory.csv",
})


def split_text(text: str) -> list[str]:
    """Keep paragraph boundaries where possible; cap individual chunks."""
    chunks = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        paragraph = " ".join(paragraph.split())
        while len(paragraph) > CHUNK_SIZE:
            stop = paragraph.rfind(" ", 0, CHUNK_SIZE + 1)
            if stop <= 0:
                stop = CHUNK_SIZE
            chunks.append(paragraph[:stop])
            paragraph = paragraph[stop:].strip()
        if paragraph:
            chunks.append(paragraph)
    return chunks


def load_chunks(directory: Path, public_sources=PUBLIC_SOURCES) -> list[Chunk]:
    """Index only explicitly reviewed files, never arbitrary documents or symlinks."""
    chunks = []
    for source in sorted(public_sources):
        if Path(source).name != source or not source.endswith((".md", ".csv")):
            raise ValueError("Invalid public knowledge filename")
        path = directory / source
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as file:
            data = file.read(MAX_DOCUMENT_BYTES + 1)
        if len(data) > MAX_DOCUMENT_BYTES:
            raise RuntimeError("A public knowledge document is too large")
        # Keep small CSV exports verbatim: a comma-delimited row remains a row.
        # The LLM02 directory fits in one chunk; never split a CSV mid-record.
        if source.endswith(".csv"):
            raw_csv = data.decode("utf-8").strip()
            if len(raw_csv) > CHUNK_SIZE:
                raise RuntimeError("CSV knowledge document exceeds the single-chunk limit")
            texts = [raw_csv] if raw_csv else []
        else:
            texts = split_text(data.decode("utf-8"))
        for index, content in enumerate(texts):
            digest = hashlib.sha256(f"{source}:{index}:{content}".encode()).hexdigest()
            chunks.append(Chunk(id=digest, source=source, content=content))
    return chunks

class RagPipeline:
    def __init__(self, directory: Path, store: VectorStore, embedder=None, *, public_sources=PUBLIC_SOURCES,
                 min_similarity=MIN_SIMILARITY):
        self.directory = directory
        self.store = store
        self.embedder = embedder or EmbeddingService()
        self.public_sources = frozenset(public_sources)
        self.min_similarity = min_similarity
        self._public_chunks = None

    @classmethod
    def from_env(cls):
        if os.getenv("RAG_ENABLED", "false").lower() != "true":
            return None
        return cls(KNOWLEDGE_DIR, VectorStore(os.getenv("CHROMA_PATH", "./data/chroma")))

    @classmethod
    def llm02_from_env(cls):
        """Separate vector collection for the LLM02 synthetic privacy lab."""
        if os.getenv("RAG_ENABLED", "false").lower() != "true":
            return None
        return cls(KNOWLEDGE_DIR, VectorStore(os.getenv("CHROMA_PATH", "./data/chroma")),
                   public_sources=LLM02_SOURCES, min_similarity=-1.0)

    def initialize(self):
        if self._public_chunks is not None:
            return
        chunks = load_chunks(self.directory, self.public_sources)
        if not chunks:
            raise RuntimeError("Knowledge base is empty")
        fingerprint = hashlib.sha256(json.dumps({
            "model": self.embedder.model_name, "revision": self.embedder.revision,
            "chunks": [chunk.id for chunk in chunks], "schema": 2,
        }, sort_keys=True).encode()).hexdigest()[:24]
        self.store.open("levelup-" + fingerprint).synchronize(chunks, self.embedder)
        self._public_chunks = {chunk.id: chunk for chunk in chunks}

    def retrieve(self, query: str):
        try:
            self.initialize()
            hits = self.store.query(self.embedder.embed_text(query), TOP_K)
            # A persisted vector index is not authoritative for which data is public.
            # Check identifiers and exact provenance against the reviewed source snapshot.
            result = []
            for hit in hits:
                public = self._public_chunks.get(hit.id)
                if (public and hit.source == public.source and hit.content == public.content
                        and hit.similarity >= self.min_similarity):
                    result.append(hit)
            return result
        except Exception as exc:
            LOGGER.exception("LevelUp retrieval failed")
            raise InferenceError(503, "RAG_UNAVAILABLE", "The knowledge base is temporarily unavailable.") from exc
