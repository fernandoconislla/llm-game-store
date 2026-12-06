"""Local sentence embeddings. Model loading is lazy."""
import os

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DIMENSIONS = 384


class EmbeddingService:
    def __init__(self):
        self.model_name = MODEL_NAME
        self.revision = os.getenv("EMBEDDING_REVISION") or None
        self._model = None

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, revision=self.revision,
                                              device="cpu", trust_remote_code=False)
            if self._model.get_sentence_embedding_dimension() != DIMENSIONS:
                self._model = None
                raise RuntimeError("Unexpected embedding dimension")
        return self._model

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._load().encode(texts, normalize_embeddings=True,
                                   convert_to_numpy=True, show_progress_bar=False).tolist()

    def embed_text(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]
