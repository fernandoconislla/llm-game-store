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


def load_chunks(directory: Path) -> list[Chunk]:
    chunks = []
    for path in sorted(directory.glob("*.md")):
        if not path.is_file() or path.is_symlink():
            continue
        for index, content in enumerate(split_text(path.read_text(encoding="utf-8"))):
            digest = hashlib.sha256(f"{path.name}:{index}:{content}".encode()).hexdigest()
            chunks.append(Chunk(id=digest, source=path.name, content=content))
    return chunks


class RagPipeline:
    def __init__(self, directory: Path, store: VectorStore, embedder=None):
        self.directory = directory
        self.store = store
        self.embedder = embedder or EmbeddingService()
        self._ready = False

    @classmethod
    def from_env(cls):
        if os.getenv("RAG_ENABLED", "false").lower() != "true":
            return None
        return cls(KNOWLEDGE_DIR, VectorStore(os.getenv("CHROMA_PATH", "./data/chroma")))

    def initialize(self):
        if self._ready:
            return
        chunks = load_chunks(self.directory)
        if not chunks:
            raise RuntimeError("Knowledge base is empty")
        fingerprint = hashlib.sha256(json.dumps({
            "model": self.embedder.model_name, "revision": self.embedder.revision,
            "chunks": [chunk.id for chunk in chunks], "schema": 1,
        }, sort_keys=True).encode()).hexdigest()[:24]
        self.store.open("levelup-" + fingerprint).synchronize(chunks, self.embedder)
        self._ready = True

    def retrieve(self, query: str):
        try:
            self.initialize()
            hits = self.store.query(self.embedder.embed_text(query), TOP_K)
            return [hit for hit in hits if hit.similarity >= MIN_SIMILARITY]
        except Exception as exc:
            LOGGER.exception("LevelUp retrieval failed")
            raise InferenceError(503, "RAG_UNAVAILABLE", "The knowledge base is temporarily unavailable.") from exc
