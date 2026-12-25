from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import json
import re
import logging
from pathlib import Path
from threading import RLock
from typing import Iterable

from app.assistant import minilm
from app.core.config import get_settings


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    source_id: str
    source_type: str
    title: str
    text: str
    chunk_index: int


@dataclass(frozen=True, slots=True)
class RAGDocument:
    source_id: str
    source_type: str
    title: str
    text: str


class RAGService:
    INDEX_VERSION = "rag-v3"

    def __init__(
        self,
        *,
        index_directory: str | Path | None = None,
        embedding_model: str | None = None,
    ) -> None:
        settings = get_settings()
        root = index_directory or Path(settings.rag_index_directory)
        self.index_directory = Path(root)
        self.embedding_model_name = embedding_model or settings.rag_embedding_model
        self._onnx_directory = settings.rag_onnx_directory
        if self._onnx_directory and self.embedding_model_name != minilm.MODEL:
            raise ValueError("The bundled ONNX tokenizer and weights require all-MiniLM-L6-v2")
        self._encoder_id = f"{minilm.REVISION}/{minilm.WEIGHTS}" if self._onnx_directory else "sentence-transformers"
        self._lock = RLock()
        self._embedder = None
        self._index = None
        self._chunks: list[RetrievedChunk] = []
        self._unavailable = False
        self._load()

    def _load(self) -> None:
        self.index_directory.mkdir(parents=True, exist_ok=True)
        metadata_path = self.index_directory / "metadata.json"
        index_path = self.index_directory / "index.faiss"
        if not metadata_path.exists() or not index_path.exists():
            return
        try:
            import faiss

            self._index = faiss.read_index(str(index_path))
            payload = json.loads(metadata_path.read_text(encoding="utf-8"))
            if (
                payload.get("index_version") != self.INDEX_VERSION
                or payload.get("embedding_model") != self.embedding_model_name
                or payload.get("encoder", "sentence-transformers") != self._encoder_id
            ):
                raise ValueError("Embedding model changed")
            self._chunks = [RetrievedChunk(**item) for item in payload.get("chunks", [])]
            if self._index.ntotal != len(self._chunks):
                raise ValueError("Index metadata mismatch")
        except Exception:
            self._index = None
            self._chunks = []

    def _get_embedder(self):
        with self._lock:
            if self._embedder is None:
                if self._onnx_directory:
                    self._embedder = minilm.MiniLMEncoder(self._onnx_directory)
                    return self._embedder
                try:
                    from sentence_transformers import SentenceTransformer
                except ImportError as exc:
                    raise RuntimeError("sentence-transformers is not installed") from exc
                self._embedder = SentenceTransformer(self.embedding_model_name, local_files_only=get_settings().rag_local_only, device="cpu")
        return self._embedder

    def ingest(self, documents: Iterable[RAGDocument], *, replace: bool = False) -> int:
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        import faiss
        import numpy as np

        document_list = list(documents)
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=700,
            chunk_overlap=100,
            separators=["\n\n", "\n", ". ", "; ", " ", ""],
            length_function=len,
        )
        chunks: list[RetrievedChunk] = []
        for document in document_list:
            text = "\n\n".join(" ".join(line.split()) for line in document.text.splitlines() if line.strip())
            if not text:
                continue
            for chunk_index, chunk_text in enumerate(splitter.split_text(text)):
                chunks.append(
                    RetrievedChunk(
                        source_id=document.source_id,
                        source_type=document.source_type,
                        title=document.title,
                        text=chunk_text,
                        chunk_index=chunk_index,
                    )
                )
        if not chunks:
            return 0

        try:
            embeddings = self._encode([chunk.text for chunk in chunks])
        except Exception as exc:
            logging.getLogger(__name__).warning("Using keyword retrieval: %s", type(exc).__name__)
            with self._lock:
                self._unavailable = True
                self._index = None
                self._chunks = chunks if replace else self._chunks + chunks
            return len(chunks)
        with self._lock:
            if replace or self._index is None:
                index = faiss.IndexFlatIP(embeddings.shape[1])
                combined_chunks = chunks
            else:
                index = self._index or faiss.IndexFlatIP(embeddings.shape[1])
                combined_chunks = [*self._chunks, *chunks]
            if index is not None:
                index.add(embeddings)
            self._index = index
            self._unavailable = False
            self._chunks = combined_chunks
            faiss.write_index(index, str(self.index_directory / "index.faiss"))
            metadata = {
                "index_version": self.INDEX_VERSION,
                "embedding_model": self.embedding_model_name,
                "encoder": self._encoder_id,
                "updated_at": datetime.now(UTC).isoformat(),
                "chunks": [asdict(chunk) for chunk in combined_chunks],
            }
            (self.index_directory / "metadata.json").write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        return len(chunks)

    @property
    def ready(self):
        return bool(self._chunks)

    @property
    def retrieval_mode(self):
        if not self.ready:
            return "unavailable"
        if self._index is None or self._unavailable:
            return "keyword"
        return "semantic"

    def _encode(self, texts):
        if self._onnx_directory:
            return self._get_embedder().encode(texts)
        return self._get_embedder().encode(
            texts, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False
        ).astype("float32")

    def _keyword(self, query: str, top_k: int):
        words = set(re.findall(r"[\w+#]{3,}", query.casefold()))
        words -= {"the", "and", "for", "what", "how", "should", "can", "with", "are", "from", "your"}
        ranked = [(len(words.intersection(re.findall(r"[\w+#]{3,}", c.text.casefold()))), c) for c in self._chunks]
        return [c for score, c in sorted(ranked, key=lambda pair: -pair[0]) if score][:top_k]

    def retrieve(self, query: str, *, top_k: int = 5) -> list[RetrievedChunk]:
        import numpy as np

        if not query.strip() or not self._chunks:
            return []
        top_k = min(max(1, top_k), len(self._chunks))
        with self._lock:
            if self._index is None or self._unavailable:
                return self._keyword(query, top_k)
            try:
                scores, indices = self._index.search(self._encode([query]), top_k)
            except Exception as exc:
                logging.getLogger(__name__).warning("Falling back to keyword search: %s", type(exc).__name__)
                self._unavailable = True
                return self._keyword(query, top_k)
            result = [
                self._chunks[i] for score, i in zip(scores[0], indices[0], strict=True)
                if 0 <= i < len(self._chunks) and np.isfinite(score) and score >= 0.35
            ]
            return result or self._keyword(query, top_k)
