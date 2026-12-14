"""Article-level aggregation over chunk-level retrieval results."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import faiss
import numpy as np
import pyarrow.parquet as pq

from legalrag.retrieval import bm25
from legalrag.retrieval.dense import DenseEncoder
from legalrag.retrieval.hybrid import rrf_fuse
from legalrag.retrieval.index import load_index_manifest
from legalrag.retrieval.reranker import Reranker
from legalrag.utils.io import read_jsonl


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
        rerank: bool = False,
        rrf_k: int = 60,
        k_each: int = 50,
        rerank_top_n: int = 10,
    ) -> None:
        if backend not in {"bm25", "dense", "hybrid"}:
            raise ValueError("Retriever backend must be bm25, dense, or hybrid.")
        if rrf_k < 0 or k_each <= 0 or rerank_top_n <= 0:
            raise ValueError("RRF and reranker limits are invalid.")
        self.backend = backend
        self.rrf_k = rrf_k
        self.k_each = k_each
        self.rerank_top_n = rerank_top_n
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
        articles_path = Path(settings["paths"]["data"]) / corpus_size / "articles.jsonl"
        self.articles = {
            (str(article["law_key"]), str(article["article_id"])): article
            for article in read_jsonl(articles_path)
        }
        self.model = None
        self.bm25_index = None
        self.dense_index = None
        if backend in {"bm25", "hybrid"}:
            self.bm25_index = bm25.load_index(self.index_dir / "bm25")
        if backend in {"dense", "hybrid"}:
            self.dense_index = faiss.read_index(str(self.index_dir / "faiss.index"))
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
        self.reranker = None
        if rerank:
            rerank_config = retrieval_settings["reranker"]
            self.reranker = Reranker(
                rerank_config["model_path"],
                Path(settings["cache"]["directory"]) / "reranker",
                max_length=int(rerank_config["max_length"]),
                batch_size=int(rerank_config["batch_size"]),
            )

    def search(
        self, query: str, *, top_k: int, chunk_candidates: int = 100
    ) -> list[dict[str, Any]]:
        """Search and return ranked articles using the existing public contract."""
        results, _ = self.search_with_timings(query, top_k=top_k, chunk_candidates=chunk_candidates)
        return results

    def search_with_timings(
        self,
        query: str,
        *,
        top_k: int,
        chunk_candidates: int = 100,
        progress_callback: Callable[[str, str, float | None], None] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, float]]:
        """Search chunks and merge their best scores by canonical article key."""
        if top_k <= 0 or chunk_candidates <= 0:
            raise ValueError("Retrieval cutoffs must be positive.")
        if progress_callback is not None:
            progress_callback("retrieve", "start", None)
        retrieval_started = time.perf_counter()
        candidate_count = min(len(self.chunks), max(top_k, chunk_candidates))
        if self.backend == "bm25":
            if self.bm25_index is None:
                raise RuntimeError("BM25 index is not initialized.")
            positions, scores = bm25.search(self.bm25_index, query, candidate_count)
        elif self.backend == "dense":
            positions, scores = self._dense_search(query, candidate_count)
        else:
            if self.bm25_index is None:
                raise RuntimeError("BM25 index is not initialized.")
            bm25_positions, _ = bm25.search(self.bm25_index, query, self.k_each)
            dense_positions, _ = self._dense_search(query, self.k_each)
            fused = rrf_fuse(
                [bm25_positions, dense_positions],
                rrf_k=self.rrf_k,
                limit=min(len(self.chunks), self.k_each * 2),
            )
            positions = [position for position, _ in fused]
            scores = [score for _, score in fused]

        retrieve_ms = (time.perf_counter() - retrieval_started) * 1000
        if progress_callback is not None:
            progress_callback("retrieve", "done", retrieve_ms)
            progress_callback("rerank", "start", None)
        rerank_started = time.perf_counter()
        if self.reranker is not None:
            positions = positions[: self.rerank_top_n]
            scores = self.reranker.score(
                query,
                [self.chunks[position] for position in positions],
            )
        elif self.backend == "hybrid":
            minimum = min(scores, default=0.0)
            span = max(scores, default=0.0) - minimum
            scores = [(score - minimum) / span if span > 0 else 1.0 for score in scores]
        rerank_ms = (time.perf_counter() - rerank_started) * 1000
        if progress_callback is not None:
            progress_callback("rerank", "done", rerank_ms)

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
        results: list[dict[str, Any]] = []
        for key, score in ranked:
            article = self.articles.get(key)
            if article is None:
                raise ValueError(f"Retrieved article is absent from corpus metadata: {key!r}")
            results.append(
                {
                    "law_key": key[0],
                    "law_id": str(article["law_id"]),
                    "article_id": str(article["article_id"]),
                    "law_year": article.get("law_year"),
                    "title": str(article["title"]),
                    "text": str(article["text"]),
                    "score": float(score),
                }
            )
        return results, {"retrieve_ms": retrieve_ms, "rerank_ms": rerank_ms}

    def _dense_search(self, query: str, count: int) -> tuple[list[int], list[float]]:
        if self.model is None or self.dense_index is None:
            raise RuntimeError("Dense retrieval is not initialized.")
        query_vector = self.model.encode_queries([query])
        scores_array, positions_array = self.dense_index.search(
            np.ascontiguousarray(query_vector, dtype=np.float32),
            min(len(self.chunks), count),
        )
        return positions_array[0].tolist(), scores_array[0].tolist()

    def close(self) -> None:
        if self.model is not None:
            self.model.close()
        if self.reranker is not None:
            self.reranker.close()
