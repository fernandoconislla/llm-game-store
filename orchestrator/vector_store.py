"""Persistent local Chroma collection with explicit vectors."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    content: str


@dataclass(frozen=True)
class Hit:
    id: str
    source: str
    content: str
    similarity: float


class VectorStore:
    def __init__(self, path: str):
        self.path = path
        self._client = None
        self._collection = None

    def open(self, name: str):
        if self._client is None:
            import chromadb
            from chromadb.config import Settings
            self._client = chromadb.PersistentClient(
                path=self.path, settings=Settings(anonymized_telemetry=False))
        self._collection = self._client.get_or_create_collection(
            name=name, embedding_function=None,
            configuration={"hnsw": {"space": "cosine"}})
        return self

    def synchronize(self, chunks: list[Chunk], embedder):
        collection = self._collection
        wanted = {chunk.id for chunk in chunks}
        existing = set(collection.get(include=[])["ids"])
        missing = [chunk for chunk in chunks if chunk.id not in existing]
        if missing:
            collection.upsert(ids=[chunk.id for chunk in missing],
                              documents=[chunk.content for chunk in missing],
                              metadatas=[{"source": chunk.source} for chunk in missing],
                              embeddings=embedder.embed_batch([chunk.content for chunk in missing]))
        stale = sorted(existing - wanted)
        if stale:
            collection.delete(ids=stale)

    def query(self, vector: list[float], top_k: int = 3) -> list[Hit]:
        count = self._collection.count()
        if not count:
            return []
        result = self._collection.query(query_embeddings=[vector], n_results=min(top_k, count),
                                        include=["documents", "metadatas", "distances"])
        return [Hit(id=cid, source=meta["source"], content=doc, similarity=1.0-float(distance))
                for cid, meta, doc, distance in zip(result["ids"][0], result["metadatas"][0],
                                                     result["documents"][0], result["distances"][0])]
