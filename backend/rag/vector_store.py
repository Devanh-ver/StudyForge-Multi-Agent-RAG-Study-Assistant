import json
import logging
import threading
from pathlib import Path
from typing import Any
import numpy as np
from backend.config import get_settings

log=logging.getLogger(__name__)

class VectorStore:
    """Persistent FAISS cosine-similarity index with a local JSON metadata sidecar."""
    def __init__(self) -> None:
        self.settings=get_settings();self.directory=self.settings.path(self.settings.vector_dir)
        self.directory.mkdir(parents=True,exist_ok=True)
        self.index_path=self.directory/"chunks.faiss";self.meta_path=self.directory/"chunks.json"
        self.lock=threading.RLock();self._model=None;self._index=None;self._chunks=[]
        self._load()
    def _embedder(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model=SentenceTransformer(self.settings.embedding_model)
        return self._model
    def _load(self):
        if not self.meta_path.exists():return
        self._chunks=json.loads(self.meta_path.read_text(encoding="utf-8"))
        if self.index_path.exists():
            import faiss
            self._index=faiss.read_index(str(self.index_path))
    def _persist(self):
        self.meta_path.write_text(json.dumps(self._chunks,ensure_ascii=False),encoding="utf-8")
        if self._index is not None:
            import faiss
            faiss.write_index(self._index,str(self.index_path))
    def add(self,chunks: list[dict[str,Any]]) -> None:
        if not chunks:return
        with self.lock:
            embeddings=np.asarray(self._embedder().encode([c["text"] for c in chunks],normalize_embeddings=True),dtype="float32")
            import faiss
            if self._index is None:self._index=faiss.IndexFlatIP(embeddings.shape[1])
            self._index.add(embeddings);self._chunks.extend(chunks);self._persist()
    def search(self,query: str,top_k: int | None=None,document_ids: list[str] | None=None) -> list[dict[str,Any]]:
        with self.lock:
            if self._index is None or not self._chunks:return []
            count=min(max((top_k or self.settings.retrieval_top_k)*4,top_k or self.settings.retrieval_top_k),len(self._chunks))
            vector=np.asarray(self._embedder().encode([query],normalize_embeddings=True),dtype="float32")
            scores,indices=self._index.search(vector,count);out=[]
            for score,index in zip(scores[0],indices[0]):
                if index<0:continue
                chunk=self._chunks[int(index)]
                if document_ids and chunk["document_id"] not in document_ids:continue
                out.append({**chunk,"score":float(score)})
                if len(out)>=(top_k or self.settings.retrieval_top_k):break
            return out
    def remove_document(self,document_id: str) -> int:
        # FAISS flat indexes are rebuilt to ensure removed source text is not retrievable.
        with self.lock:
            kept=[c for c in self._chunks if c.get("document_id")!=document_id]
            removed=len(self._chunks)-len(kept)
            if not removed:return 0
            self._chunks=[];self._index=None
            for offset in range(0,len(kept),128):self.add(kept[offset:offset+128])
            if not kept:
                self.meta_path.write_text("[]",encoding="utf-8")
                if self.index_path.exists():self.index_path.unlink()
            return removed

_instance: VectorStore | None=None
_instance_lock=threading.Lock()
def get_vector_store() -> VectorStore:
    global _instance
    with _instance_lock:
        if _instance is None:_instance=VectorStore()
        return _instance
