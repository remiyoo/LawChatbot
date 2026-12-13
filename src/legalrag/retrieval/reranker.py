"""Local cross-encoder reranking with a persistent query/chunk score cache."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
from diskcache import Cache


def model_fingerprint(model_path: Path) -> str:
    if not model_path.is_dir():
        raise FileNotFoundError(f"Reranker model directory is missing: {model_path}")
    files = sorted(path for path in model_path.rglob("*") if path.is_file())
    if not files:
        raise FileNotFoundError(f"Reranker model directory is empty: {model_path}")
    digest = hashlib.sha256()
    for path in files:
        stat = path.stat()
        digest.update(path.relative_to(model_path).as_posix().encode("utf-8"))
        digest.update(str(stat.st_size).encode("ascii"))
        digest.update(str(stat.st_mtime_ns).encode("ascii"))
    return digest.hexdigest()


class Reranker:
    """Score query/article-chunk pairs with a local cross encoder."""

    def __init__(
        self,
        model_path: str | Path,
        cache_dir: str | Path,
        *,
        max_length: int,
        batch_size: int,
        model: Any | None = None,
    ) -> None:
        if max_length <= 0 or batch_size <= 0:
            raise ValueError("Reranker max_length and batch_size must be positive.")
        self.model_path = Path(model_path)
        self.model_fingerprint = model_fingerprint(self.model_path)
        if model is None:
            from sentence_transformers import CrossEncoder
            from torch import nn

            model = CrossEncoder(
                str(self.model_path),
                max_length=max_length,
                device="cpu",
                activation_fn=nn.Identity(),
            )
        self.model = model
        self.max_length = max_length
        self.batch_size = batch_size
        cache_path = Path(cache_dir)
        cache_path.mkdir(parents=True, exist_ok=True)
        self.cache = Cache(str(cache_path))

    def _cache_key(self, query: str, chunk_id: str) -> str:
        payload = json.dumps(
            [self.model_fingerprint, self.max_length, query, chunk_id],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def score(self, query: str, chunks: list[dict[str, Any]]) -> list[float]:
        """Return sigmoid-normalized scores in the same order as the chunks."""
        keys = [self._cache_key(query, str(chunk["chunk_id"])) for chunk in chunks]
        scores: list[float | None] = [self.cache.get(key) for key in keys]
        missing_indices = [index for index, value in enumerate(scores) if value is None]
        if missing_indices:
            pairs = [
                (query, f"{chunks[index].get('title', '')}\n{chunks[index]['text']}")
                for index in missing_indices
            ]
            logits = np.asarray(
                self.model.predict(
                    pairs,
                    batch_size=self.batch_size,
                    show_progress_bar=False,
                ),
                dtype=np.float64,
            ).reshape(-1)
            if logits.size != len(missing_indices):
                raise ValueError("Reranker returned a different number of scores than input pairs.")
            normalized = 1.0 / (1.0 + np.exp(-np.clip(logits, -709.0, 709.0)))
            with self.cache.transact():
                for index, value in zip(missing_indices, normalized, strict=True):
                    score = float(value)
                    scores[index] = score
                    self.cache.set(keys[index], score)
        if any(value is None for value in scores):
            raise RuntimeError("Reranker cache did not produce a score for every chunk.")
        return [float(value) for value in scores if value is not None]

    def close(self) -> None:
        self.cache.close()
