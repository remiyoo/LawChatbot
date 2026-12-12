"""Article-level aggregation over chunk-level retrieval results."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import faiss
import numpy as np
import pyarrow.parquet as pq

from legalrag.retrieval import bm25
from legalrag.retrieval.dense import DenseEncoder
from legalrag.retrieval.index import load_index_manifest


class Retriever:
    """Load one validated index and return ranked unique articles."""

    def __init__(
        self,
        *,
        corpus_size: str,
        strategy: str,
        backend: str,
        settings: Any,
        retrieval_settings: dict[str, Any],
    ) -> None:
        if backend not in {"bm25", "dense"}:
            raise ValueError("Retriever backend must be bm25 or dense.")
        self.backend = backend
        self.index_dir, manifest, chunks = load_index_manifest(
            corpus_size=corpus_size,
            strategy=strategy,
            settings=settings,
            retrieval_settings=retrieval_settings,
        )
        metadata_path = self.index_dir / manifest["chunk_metadata"]
        metadata = pq.read_table(metadata_path).to_pylist()
        if [row["chunk_id"] for row in metadata] != [chunk["chunk_id"] for chunk in chunks]:
            raise ValueError("Parquet chunk metadata does not match the chunk input.")
        self.chunks = chunks
        self.model = None
        if backend == "bm25":
            self.index = bm25.load_index(self.index_dir / "bm25")
        else:
            self.index = faiss.read_index(str(self.index_dir / "faiss.index"))
            embedding = retrieval_settings["embedding"]
            self.model = DenseEncoder(
                embedding["model_path"],
                Path(settings["cache"]["directory"]) / "embeddings",
                batch_size=int(embedding["batch_size"]),
                max_seq_length=int(embedding["max_seq_length"]),
                query_prefix=str(embedding["query_prefix"]),
                passage_prefix=str(embedding["passage_prefix"]),
                normalize_embeddings=bool(embedding["normalize_embeddings"]),
            )

    def search(
        self, query: str, *, top_k: int, chunk_candidates: int = 100
    ) -> list[dict[str, Any]]:
        """Search chunks and merge their best scores by canonical article key."""
        if top_k <= 0 or chunk_candidates <= 0:
            raise ValueError("Retrieval cutoffs must be positive.")
        candidate_count = min(len(self.chunks), max(top_k, chunk_candidates))
        if self.backend == "bm25":
            positions, scores = bm25.search(self.index, query, candidate_count)
        else:
            if self.model is None:
                raise RuntimeError("Dense query encoder is not initialized.")
            query_vector = self.model.encode_queries([query])
            scores_array, positions_array = self.index.search(
                np.ascontiguousarray(query_vector, dtype=np.float32),
                candidate_count,
            )
            positions = positions_array[0].tolist()
            scores = scores_array[0].tolist()

        article_scores: dict[tuple[str, str], float] = {}
        for position, score in zip(positions, scores, strict=True):
            if position < 0 or position >= len(self.chunks):
                continue
            chunk = self.chunks[position]
            key = str(chunk["law_key"]), str(chunk["article_id"])
            article_scores[key] = max(score, article_scores.get(key, float("-inf")))
        ranked = sorted(
            article_scores.items(),
            key=lambda item: (-item[1], item[0][0], item[0][1]),
        )[:top_k]
        return [
            {"law_key": key[0], "article_id": key[1], "score": float(score)}
            for key, score in ranked
        ]

    def close(self) -> None:
        if self.model is not None:
            self.model.close()
