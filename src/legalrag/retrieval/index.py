"""Build resumable BM25 and dense indexes for a selected corpus subset."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import faiss
import pyarrow as pa
import pyarrow.parquet as pq

from legalrag.retrieval.bm25 import build_index as build_bm25_index
from legalrag.retrieval.dense import DenseEncoder, build_faiss_index, model_fingerprint
from legalrag.utils.io import read_jsonl


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def config_fingerprint(
    retrieval_settings: dict[str, Any],
    model_path: str | Path,
) -> str:
    if (
        "rerank_candidate_mode" in retrieval_settings
        and retrieval_settings["rerank_candidate_mode"] != "chunk_top10"
    ):
        raise ValueError("Unsupported rerank candidate mode for index fingerprint.")
    index_settings = {
        key: value for key, value in retrieval_settings.items() if key != "rerank_candidate_mode"
    }
    payload = {
        "retrieval": index_settings,
        "embedding_model": model_fingerprint(Path(model_path)),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _metadata_table(chunks: list[dict[str, Any]]) -> pa.Table:
    records = [
        {
            "chunk_id": str(chunk["chunk_id"]),
            "law_id": str(chunk["law_id"]),
            "law_key": str(chunk["law_key"]),
            "article_id": str(chunk["article_id"]),
            "clause": None if chunk["clause"] is None else str(chunk["clause"]),
            "text": str(chunk["text"]),
            "parent_id": str(chunk["parent_id"]),
            "n_tokens": int(chunk["n_tokens"]),
            "title": str(chunk.get("title", "")),
        }
        for chunk in chunks
    ]
    return pa.Table.from_pylist(records)


def _is_resumable(
    index_dir: Path,
    chunk_hash: str,
    config_hash: str,
) -> dict[str, Any] | None:
    manifest_path = index_dir / "manifest.json"
    required = (
        index_dir / "bm25" / "params.index.json",
        index_dir / "faiss.index",
        index_dir / "chunk_meta.parquet",
    )
    if not manifest_path.is_file() or not all(path.is_file() for path in required):
        return None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("chunk_sha256") == chunk_hash and manifest.get("config_sha256") == config_hash:
        return manifest
    return None


def _register_index(index_root: Path, key: str, manifest: dict[str, Any]) -> None:
    path = index_root / "manifest.json"
    existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    indexes = existing.setdefault("indexes", {})
    indexes[key] = {
        "corpus_size": manifest["corpus_size"],
        "strategy": manifest["strategy"],
        "chunk_count": manifest["chunk_count"],
        "embedding_model": manifest["embedding_model"],
        "embedding_max_seq_length": manifest["embedding_max_seq_length"],
        "embedding_dimension": manifest["embedding_dimension"],
        "manifest_path": f"{key}/manifest.json",
        "config_sha256": manifest["config_sha256"],
    }
    _write_json(path, existing)


def build_index(
    *,
    corpus_size: str,
    strategy: str,
    resume: bool,
    settings: Any,
    retrieval_settings: dict[str, Any],
) -> dict[str, Any]:
    """Build both retrieval indexes, resuming cached embeddings when possible."""
    if corpus_size not in {"small", "tiny"}:
        raise ValueError("T06 only builds indexes for the small or tiny corpus.")
    if strategy not in {"fixed", "structure"}:
        raise ValueError("Index strategy must be fixed or structure.")

    data_root = Path(settings["paths"]["data"])
    index_root = Path(settings["paths"]["index"])
    cache_root = Path(settings["cache"]["directory"]) / "embeddings"
    model_path = Path(retrieval_settings["embedding"]["model_path"])
    chunk_path = data_root / corpus_size / f"chunks_{strategy}.jsonl"
    if not chunk_path.is_file():
        raise FileNotFoundError(f"Chunk file not found: {chunk_path}. Run the chunk task first.")
    if not model_path.is_dir():
        raise FileNotFoundError(f"Embedding model directory is missing: {model_path}")

    chunk_hash = _sha256(chunk_path)
    config_hash = config_fingerprint(retrieval_settings, model_path)
    index_dir = index_root / corpus_size / strategy
    if resume:
        reusable = _is_resumable(index_dir, chunk_hash, config_hash)
        if reusable is not None:
            reusable["resumed"] = True
            _register_index(index_root, f"{corpus_size}/{strategy}", reusable)
            return reusable

    chunks = list(read_jsonl(chunk_path))
    if not chunks:
        raise ValueError(f"Chunk file contains no records: {chunk_path}")
    index_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = index_dir / "manifest.json"
    if manifest_path.is_file():
        manifest_path.unlink()
    started = time.perf_counter()

    metadata_path = index_dir / "chunk_meta.parquet"
    pq.write_table(_metadata_table(chunks), metadata_path, compression="zstd")

    bm25_dir = index_dir / "bm25"
    build_bm25_index(chunks, bm25_dir)

    embedding_config = retrieval_settings["embedding"]
    encoder = DenseEncoder(
        model_path,
        cache_root,
        batch_size=int(embedding_config["batch_size"]),
        max_seq_length=int(embedding_config["max_seq_length"]),
        query_prefix=str(embedding_config["query_prefix"]),
        passage_prefix=str(embedding_config["passage_prefix"]),
        normalize_embeddings=bool(embedding_config["normalize_embeddings"]),
    )
    try:
        vectors = encoder.encode_passages([str(chunk["text"]) for chunk in chunks])
        dense_index = build_faiss_index(vectors)
        faiss.write_index(dense_index, str(index_dir / "faiss.index"))
        cache_hits = encoder.cache_hits
        cache_misses = encoder.cache_misses
    finally:
        encoder.close()

    manifest = {
        "corpus_size": corpus_size,
        "strategy": strategy,
        "chunk_count": len(chunks),
        "chunk_sha256": chunk_hash,
        "config_sha256": config_hash,
        "embedding_model": str(model_path),
        "embedding_max_seq_length": int(embedding_config["max_seq_length"]),
        "embedding_dimension": int(vectors.shape[1]),
        "normalized_embeddings": bool(embedding_config["normalize_embeddings"]),
        "bm25_index": "bm25/",
        "dense_index": "faiss.index",
        "chunk_metadata": "chunk_meta.parquet",
        "cache_directory": str(cache_root),
        "cache_hits": cache_hits,
        "cache_misses": cache_misses,
        "build_seconds": time.perf_counter() - started,
        "resumed": False,
    }
    _write_json(index_dir / "manifest.json", manifest)
    _register_index(index_root, f"{corpus_size}/{strategy}", manifest)
    return manifest


def load_index_manifest(
    *,
    corpus_size: str,
    strategy: str,
    settings: Any,
    retrieval_settings: dict[str, Any],
) -> tuple[Path, dict[str, Any], list[dict[str, Any]]]:
    """Validate an index manifest against its chunks and current config."""
    data_root = Path(settings["paths"]["data"])
    index_dir = Path(settings["paths"]["index"]) / corpus_size / strategy
    manifest_path = index_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Index manifest is missing: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("corpus_size") != corpus_size or manifest.get("strategy") != strategy:
        raise ValueError("Index manifest does not match the requested corpus and strategy.")
    chunk_path = data_root / corpus_size / f"chunks_{strategy}.jsonl"
    if not chunk_path.is_file() or _sha256(chunk_path) != manifest.get("chunk_sha256"):
        raise ValueError("Index manifest is stale: chunk input does not match.")
    expected_config_hash = config_fingerprint(
        retrieval_settings,
        retrieval_settings["embedding"]["model_path"],
    )
    if expected_config_hash != manifest.get("config_sha256"):
        raise ValueError("Index manifest is stale: retrieval configuration changed.")
    chunks = list(read_jsonl(chunk_path))
    if len(chunks) != manifest.get("chunk_count"):
        raise ValueError("Index manifest is stale: chunk count does not match.")
    return index_dir, manifest, chunks
