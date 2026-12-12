"""Sentence-transformer embeddings with a persistent per-text cache."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
from diskcache import Cache
from sentence_transformers import SentenceTransformer


def model_fingerprint(model_path: Path) -> str:
    config_path = model_path / "config.json"
    if not config_path.is_file():
        raise FileNotFoundError(f"Embedding model config is missing: {config_path}")
    files = [config_path]
    files.extend(
        path
        for path in model_path.iterdir()
        if path.is_file() and path.suffix in {".bin", ".safetensors"}
    )
    digest = hashlib.sha256()
    for path in sorted(files):
        stat = path.stat()
        digest.update(path.name.encode("utf-8"))
        digest.update(str(stat.st_size).encode("ascii"))
        digest.update(str(stat.st_mtime_ns).encode("ascii"))
        if path == config_path:
            digest.update(path.read_bytes())
    return digest.hexdigest()


class DenseEncoder:
    """Encode passages and queries using cached normalized E5 vectors."""

    def __init__(
        self,
        model_path: str | Path,
        cache_dir: str | Path,
        *,
        batch_size: int,
        max_seq_length: int,
        query_prefix: str,
        passage_prefix: str,
        normalize_embeddings: bool,
    ) -> None:
        self.model_path = Path(model_path)
        if not self.model_path.is_dir():
            raise FileNotFoundError(f"Embedding model directory is missing: {self.model_path}")
        if batch_size <= 0 or max_seq_length <= 0:
            raise ValueError("Embedding batch size and max sequence length must be positive.")
        self.model_fingerprint = model_fingerprint(self.model_path)
        self.query_prefix = query_prefix
        self.passage_prefix = passage_prefix
        self.normalize_embeddings = normalize_embeddings
        self.batch_size = batch_size
        self.model = SentenceTransformer(str(self.model_path), device="cpu")
        self.model.max_seq_length = max_seq_length
        cache_path = Path(cache_dir)
        cache_path.mkdir(parents=True, exist_ok=True)
        self.cache = Cache(str(cache_path))
        self.cache_hits = 0
        self.cache_misses = 0

    def _key(self, prefix: str, text: str) -> str:
        payload = json.dumps(
            [self.model_fingerprint, prefix, text],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def encode(self, texts: list[str], *, query: bool) -> np.ndarray:
        """Return vectors, filling and persisting any cache misses in batches."""
        prefix = self.query_prefix if query else self.passage_prefix
        output: list[np.ndarray | None] = [None] * len(texts)
        for batch_start in range(0, len(texts), self.batch_size):
            batch = texts[batch_start : batch_start + self.batch_size]
            keys = [self._key(prefix, text) for text in batch]
            pending_positions: list[int] = []
            pending_texts: list[str] = []
            for position, key in enumerate(keys):
                vector = self.cache.get(key)
                if vector is None:
                    pending_positions.append(position)
                    pending_texts.append(prefix + batch[position])
                    self.cache_misses += 1
                else:
                    output[batch_start + position] = np.asarray(vector, dtype=np.float32)
                    self.cache_hits += 1

            if pending_texts:
                encoded = self.model.encode(
                    pending_texts,
                    batch_size=self.batch_size,
                    convert_to_numpy=True,
                    normalize_embeddings=self.normalize_embeddings,
                    show_progress_bar=False,
                )
                cache_items: list[tuple[str, np.ndarray]] = []
                for position, vector in zip(pending_positions, encoded, strict=True):
                    normalized = np.asarray(vector, dtype=np.float32)
                    output[batch_start + position] = normalized
                    cache_items.append((keys[position], normalized))
                with self.cache.transact():
                    for key, vector in cache_items:
                        self.cache.set(key, vector)

        if not output:
            dimension = int(self.model.get_sentence_embedding_dimension() or 0)
            return np.empty((0, dimension), dtype=np.float32)
        if any(vector is None for vector in output):
            raise RuntimeError("Embedding cache did not produce a vector for every input.")
        return np.stack(output).astype(np.float32, copy=False)

    def encode_passages(self, texts: list[str]) -> np.ndarray:
        return self.encode(texts, query=False)

    def encode_queries(self, texts: list[str]) -> np.ndarray:
        return self.encode(texts, query=True)

    def close(self) -> None:
        self.cache.close()


def build_faiss_index(
    vectors: np.ndarray,
) -> Any:
    """Build an exact inner-product Faiss index from normalized vectors."""
    import faiss

    if vectors.ndim != 2 or vectors.shape[0] == 0:
        raise ValueError("Dense index requires a non-empty matrix of vectors.")
    index = faiss.IndexFlatIP(int(vectors.shape[1]))
    index.add(np.ascontiguousarray(vectors, dtype=np.float32))
    return index
