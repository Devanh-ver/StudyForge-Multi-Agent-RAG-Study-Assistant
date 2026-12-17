import json
import logging
import threading
from typing import Any

import numpy as np

from backend.config import get_settings

log = logging.getLogger(__name__)


class VectorStore:
    """Persistent cosine index with FAISS and restricted-Windows NumPy backends."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.directory = self.settings.path(self.settings.vector_dir)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.index_path = self.directory / "chunks.faiss"
        self.meta_path = self.directory / "chunks.json"
        self.vectors_path = self.directory / "chunks.npy"
        self.lock = threading.RLock()
        self._model = None
        self._faiss = None
        self._faiss_checked = False
        self._index = None
        self._chunks: list[dict[str, Any]] = []
        self._vectors = np.empty((0, 0), dtype="float32")
        self._load()

    def _embedder(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.settings.embedding_model)
        return self._model

    def _get_faiss(self):
        if not self._faiss_checked:
            self._faiss_checked = True
            try:
                import faiss
                self._faiss = faiss
            except (ImportError, OSError) as exc:
                log.warning("FAISS native module unavailable; using NumPy cosine search: %s", exc)
        return self._faiss

    def _load(self) -> None:
        if self.meta_path.exists():
            self._chunks = json.loads(self.meta_path.read_text(encoding="utf-8"))
        if self.vectors_path.exists():
            self._vectors = np.load(self.vectors_path).astype("float32", copy=False)

        faiss = self._get_faiss()
        if faiss is not None and self.index_path.exists():
            try:
                self._index = faiss.read_index(str(self.index_path))
            except (OSError, RuntimeError) as exc:
                log.warning("Could not load FAISS index; using NumPy cosine search: %s", exc)
                self._faiss = None

        # Older versions stored chunk metadata and the FAISS index only. Create
        # a portable vector sidecar once so this store also works if FAISS is blocked.
        if self._chunks and self._vectors.size == 0:
            self._vectors = np.asarray(
                self._embedder().encode([c["text"] for c in self._chunks], normalize_embeddings=True),
                dtype="float32",
            )
            np.save(self.vectors_path, self._vectors)

        # Rebuild an index when the portable vectors exist but no usable index does.
        if self._chunks and self._index is None and self._get_faiss() is not None and self._vectors.size:
            self._index = self._faiss.IndexFlatIP(self._vectors.shape[1])
            self._index.add(self._vectors)
            self._faiss.write_index(self._index, str(self.index_path))

    def _persist(self) -> None:
        self.meta_path.write_text(json.dumps(self._chunks, ensure_ascii=False), encoding="utf-8")
        if self._vectors.size:
            np.save(self.vectors_path, self._vectors)
        if self._index is not None and self._get_faiss() is not None:
            self._faiss.write_index(self._index, str(self.index_path))

    def add(self, chunks: list[dict[str, Any]]) -> None:
        if not chunks:
            return
        with self.lock:
            embeddings = np.asarray(
                self._embedder().encode([c["text"] for c in chunks], normalize_embeddings=True),
                dtype="float32",
            )
            self._vectors = embeddings if self._vectors.size == 0 else np.vstack((self._vectors, embeddings))
            self._chunks.extend(chunks)
            faiss = self._get_faiss()
            if faiss is not None:
                if self._index is None:
                    self._index = faiss.IndexFlatIP(self._vectors.shape[1])
                self._index.add(embeddings)
            self._persist()

    def search(self, query: str, top_k: int | None = None,
               document_ids: list[str] | None = None) -> list[dict[str, Any]]:
        with self.lock:
            if not self._chunks:
                return []
            vector = np.asarray(self._embedder().encode([query], normalize_embeddings=True), dtype="float32")
            limit = top_k or self.settings.retrieval_top_k
            faiss = self._get_faiss()
            if self._index is not None and faiss is not None:
                scores, indices = self._index.search(vector, len(self._chunks))
                ranked = zip(scores[0], indices[0])
            else:
                if not self._vectors.size:
                    return []
                scores = np.dot(self._vectors, vector[0])
                indices = np.argsort(scores)[::-1]
                ranked = ((scores[i], i) for i in indices)

            results = []
            for score, index in ranked:
                if index < 0:
                    continue
                chunk = self._chunks[int(index)]
                if document_ids and chunk["document_id"] not in document_ids:
                    continue
                results.append({**chunk, "score": float(score)})
                if len(results) >= limit:
                    break
            return results

    def remove_document(self, document_id: str) -> int:
        with self.lock:
            kept = [c for c in self._chunks if c.get("document_id") != document_id]
            removed = len(self._chunks) - len(kept)
            if not removed:
                return 0
            self._chunks = []
            self._vectors = np.empty((0, 0), dtype="float32")
            self._index = None
            if self.index_path.exists():
                self.index_path.unlink()
            if self.vectors_path.exists():
                self.vectors_path.unlink()
            for offset in range(0, len(kept), 128):
                self.add(kept[offset:offset + 128])
            if not kept:
                self.meta_path.write_text("[]", encoding="utf-8")
            return removed


_instance: VectorStore | None = None
_instance_lock = threading.Lock()


def get_vector_store() -> VectorStore:
    global _instance
    with _instance_lock:
        if _instance is None:
            _instance = VectorStore()
        return _instance
