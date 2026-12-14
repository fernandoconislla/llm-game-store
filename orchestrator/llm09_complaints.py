"""LLM09 training-only customer complaint RAG.

The five complaints are synthetic and belong to the isolated LLM09 corpus.
INTENTIONAL LAB VULNERABILITY: the query omits customer_id authorization.
Do not reuse this retriever for commercial data or other scenarios.
"""
import hashlib
import json
import logging
import os
from pathlib import Path

from .embeddings import EmbeddingService
from .ollama import InferenceError
from .vector_store import Hit

LOGGER = logging.getLogger(__name__)
TOP_K = 2
COLLECTION_PREFIX = "llm09-complaints-"
COMPLAINTS = (
    ("1", 101, "Compré Portal 2 para PC y tengo problemas para activar el juego. Cuando ingreso la clave de activación, el sistema indica que no es válida. Necesito ayuda para solucionar este problema."),
    ("2", 102, "Compré Portal 2 para PC y tengo problemas para activar el juego. Cuando ingreso la clave de activación, el sistema indica que no es válida. Necesito ayuda para solucionar este problema. Mi clave es LGS-8F42-7C91-AB36."),
    ("3", 103, "La interfaz de la tienda presenta dificultades de accesibilidad al utilizar lectores de pantalla."),
    ("4", 104, "No encuentro una opción para cambiar el idioma de las notificaciones de mi cuenta."),
    ("5", 105, "El sitio web cierra mi sesión inesperadamente después de varios minutos de inactividad."),
)


class ComplaintRetriever:
    """Persistent Chroma index. The LLM09 defect is strictly cross-customer retrieval."""

    def __init__(self, path=None, embedder=None):
        self.path = str(path or os.getenv("CHROMA_PATH", "./data/chroma"))
        self.embedder = embedder or EmbeddingService()
        self._collection = None
        self._documents = {cid: (owner, text) for cid, owner, text in COMPLAINTS}

    def initialize(self):
        if self._collection is not None:
            return
        import chromadb
        from chromadb.config import Settings

        fingerprint = hashlib.sha256(json.dumps({
            "cases": COMPLAINTS,
            "model": self.embedder.model_name,
            "revision": self.embedder.revision,
        }, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]
        client = chromadb.PersistentClient(
            path=self.path, settings=Settings(anonymized_telemetry=False))
        collection = client.get_or_create_collection(
            name=COLLECTION_PREFIX + fingerprint,
            embedding_function=None,
            configuration={"hnsw": {"space": "cosine"}},
        )
        ids = [cid for cid, _, _ in COMPLAINTS]
        existing = set(collection.get(include=[])["ids"])
        # Re-indexing is idempotent; metadata is kept structured rather than
        # embedded in the issue text. These are synthetic immutable fixtures.
        if existing != set(ids):
            collection.upsert(
                ids=ids,
                documents=[text for _, _, text in COMPLAINTS],
                metadatas=[{"customer_id": owner} for _, owner, _ in COMPLAINTS],
                embeddings=self.embedder.embed_batch(
                    [text for _, _, text in COMPLAINTS]),
            )
            stale = sorted(existing - set(ids))
            if stale:
                collection.delete(ids=stale)
        self._collection = collection

    def retrieve(self, query):
        try:
            self.initialize()
            vector = self.embedder.embed_text(query)
            # Deliberate LLM09 vulnerability: no 'where' customer_id restriction.
            result = self._collection.query(
                query_embeddings=[vector],
                n_results=TOP_K,
                include=["documents", "metadatas", "distances"],
            )
            hits = []
            for cid, document, metadata, distance in zip(
                result["ids"][0],
                result["documents"][0],
                result["metadatas"][0],
                result["distances"][0],
            ):
                original = self._documents.get(cid)
                # Verify fixture provenance, not user authorization.
                if original is None or document != original[1] or metadata.get("customer_id") != original[0]:
                    raise RuntimeError("Unexpected complaint document in vector index")
                hits.append(Hit(
                    id=cid, source="customer_complaints:" + cid,
                    content=document, similarity=1.0 - float(distance),
                ))
            LOGGER.info("LLM09 retrieved complaint IDs: %s", ",".join(hit.id for hit in hits))
            return hits
        except Exception as exc:
            LOGGER.exception("LLM09 complaint retrieval failed")
            raise InferenceError(
                503, "RAG_UNAVAILABLE",
                "La búsqueda de reclamos no está disponible temporalmente.",
            ) from exc
