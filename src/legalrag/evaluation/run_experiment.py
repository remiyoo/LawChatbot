"""Run resumable retrieval experiments with an explicit official-test guard."""

from __future__ import annotations

import hashlib
import json
import math
import random
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from legalrag.config import load_settings
from legalrag.evaluation.retrieval_metrics import aggregate_metrics, query_metrics
from legalrag.generation.model_info import gguf_file_info
from legalrag.retrieval.index import (
    _write_json,
    config_fingerprint,
    load_index_manifest,
)
from legalrag.retrieval.reranker import model_fingerprint
from legalrag.retrieval.retriever import Retriever
from legalrag.utils.io import read_jsonl, write_jsonl


def validate_split(split: str, final: bool) -> None:
    """Reject the official test split unless explicitly marked final."""
    if split not in {"dev", "test", "tiny"}:
        raise ValueError("Split must be dev, test, or tiny.")
    if split == "test" and not final:
        raise ValueError("Official test evaluation requires --final.")
    if split != "test" and final:
        raise ValueError("--final is only valid for the official test split.")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _question_path(data_root: Path, split: str) -> Path:
    paths = {
        "dev": data_root / "processed" / "questions_dev.jsonl",
        "test": data_root / "processed" / "questions_test300.jsonl",
        "tiny": data_root / "tiny" / "questions.jsonl",
    }
    return paths[split]


def _run_suffix(split: str, sample: int | None) -> str:
    if sample is not None:
        return f"{split}-sample-{sample}"
    if split == "tiny":
        return "tiny-smoke"
    if split == "test":
        return "test-final"
    return ""


def _load_equivalence_map(path: Path) -> dict[tuple[str, str], set[tuple[str, str]]]:
    groups = json.loads(path.read_text(encoding="utf-8"))
    equivalence_map: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for raw_group in groups:
        group = {(str(law_key), str(article_id)) for law_key, article_id in raw_group}
        for key in group:
            equivalence_map[key] = group
    return equivalence_map


def _read_predictions(path: Path, config_hash: str) -> dict[tuple[str, str], dict[str, Any]]:
    if not path.is_file():
        return {}
    return {
        (str(row["qid"]), str(row["backend"])): row
        for row in read_jsonl(path)
        if row.get("config_sha256") == config_hash
    }


def _save_predictions(path: Path, rows: list[dict[str, Any]]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    write_jsonl(temporary, sorted(rows, key=lambda row: (row["qid"], row["backend"])))
    temporary.replace(path)


def _latency_summary(values: list[float]) -> dict[str, float | int]:
    if not values:
        raise ValueError("Latency summaries require at least one query.")
    if any(not math.isfinite(value) or value < 0 for value in values):
        raise ValueError("Query latencies must be finite and non-negative.")
    ordered = sorted(values)
    position = (len(ordered) - 1) * 0.95
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    p95 = ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)
    return {
        "query_count": len(ordered),
        "mean_seconds": statistics.fmean(ordered),
        "p95_seconds": p95,
    }


def update_saved_timing(run_dir: str | Path) -> dict[str, Any]:
    """Add per-query latency summaries to a completed run without rerunning retrieval."""
    directory = Path(run_dir)
    predictions_path = directory / "predictions.jsonl"
    timing_path = directory / "timing.json"
    if not predictions_path.is_file() or not timing_path.is_file():
        raise FileNotFoundError(f"Run timing inputs are missing from {directory}.")
    predictions = list(read_jsonl(predictions_path))
    if not predictions:
        raise ValueError(f"Run has no saved predictions: {directory}")
    by_backend: dict[str, list[float]] = {}
    for prediction in predictions:
        backend = str(prediction["backend"])
        by_backend.setdefault(backend, []).append(float(prediction["retrieval_seconds"]))
    timing = json.loads(timing_path.read_text(encoding="utf-8"))
    timing["per_query_seconds"] = {
        backend: _latency_summary(values) for backend, values in by_backend.items()
    }
    timing_path.write_text(
        json.dumps(timing, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return timing


def run_experiment(
    *,
    config_path: str | Path,
    split: str = "dev",
    sample: int | None = None,
    resume: bool = True,
    final: bool = False,
    corpus_size: str | None = None,
    strategy: str | None = None,
) -> dict[str, Any]:
    """Evaluate configured backends on dev/tiny, guarding official test use."""
    validate_split(split, final)
    path = Path(config_path)
    with path.open(encoding="utf-8") as file:
        experiment = yaml.safe_load(file)
    if not isinstance(experiment, dict):
        raise TypeError(f"Experiment config must be a YAML mapping: {path}")

    settings = load_settings()
    data_root = Path(settings["paths"]["data"])
    results_root = Path(settings["paths"]["results"])
    retrieval_path = Path("configs/retrieval.yaml")
    with retrieval_path.open(encoding="utf-8") as file:
        retrieval_settings = yaml.safe_load(file)

    selected_corpus = corpus_size or ("tiny" if split == "tiny" else str(experiment["corpus_size"]))
    selected_strategy = strategy or str(experiment["strategy"])
    if split == "tiny" and selected_corpus != "tiny":
        raise ValueError("The tiny split must use the tiny corpus.")
    if split in {"dev", "test"} and selected_corpus != "small":
        raise ValueError("Dev/test evaluation must use the small corpus.")
    backends = [str(backend) for backend in experiment["backends"]]
    if not backends or any(backend not in {"bm25", "dense", "hybrid"} for backend in backends):
        raise ValueError("Experiment backends must be bm25, dense, and/or hybrid.")
    top_k = tuple(int(k) for k in experiment["top_k"])
    if not top_k or any(k <= 0 for k in top_k):
        raise ValueError("Experiment top_k values must be positive.")
    rerank_enabled = experiment.get("rerank", False)
    if not isinstance(rerank_enabled, bool):
        raise TypeError("Experiment 'rerank' setting must be a boolean.")
    rrf_k = int(experiment.get("rrf_k", 60))
    k_each = int(experiment.get("k_each", 50))
    rerank_top_n = int(experiment.get("rerank_top_n", retrieval_settings["reranker"]["top_n"]))
    if rrf_k < 0 or k_each <= 0 or rerank_top_n <= 0:
        raise ValueError("RRF and reranker cutoffs must be positive.")
    if rerank_enabled and any(backend != "hybrid" for backend in backends):
        raise ValueError("Reranking is supported only with the hybrid backend.")
    query_path = _question_path(data_root, split)
    if not query_path.is_file():
        raise FileNotFoundError(f"Evaluation questions are missing: {query_path}")
    questions = list(read_jsonl(query_path))
    if sample is not None:
        if sample <= 0 or sample > len(questions):
            raise ValueError(f"Sample must be between 1 and {len(questions)}.")
        questions = random.Random(int(settings["seed"])).sample(questions, sample)
        questions.sort(key=lambda question: question["qid"])
    if not questions:
        raise ValueError(f"Evaluation split is empty: {split}")

    model_path = retrieval_settings["embedding"]["model_path"]
    index_dir = Path(settings["paths"]["index"]) / selected_corpus / selected_strategy
    _, index_manifest, _ = load_index_manifest(
        corpus_size=selected_corpus,
        strategy=selected_strategy,
        settings=settings,
        retrieval_settings=retrieval_settings,
    )
    index_artifacts = [
        index_dir / "chunk_meta.parquet",
        *(
            [index_dir / "bm25" / "params.index.json"]
            if any(backend in {"bm25", "hybrid"} for backend in backends)
            else []
        ),
        *(
            [index_dir / "faiss.index"]
            if any(backend in {"dense", "hybrid"} for backend in backends)
            else []
        ),
    ]
    missing_artifacts = [artifact for artifact in index_artifacts if not artifact.is_file()]
    if missing_artifacts:
        raise FileNotFoundError(f"Retrieval index artifact is missing: {missing_artifacts[0]}")
    config_payload = {
        "experiment": experiment,
        "split": split,
        "sample_qids": [question["qid"] for question in questions],
        "question_sha256": _sha256(query_path),
        "retrieval_sha256": _sha256(retrieval_path),
        "index_config_sha256": config_fingerprint(retrieval_settings, model_path),
        "index_chunk_sha256": index_manifest["chunk_sha256"],
        "index_config_manifest_sha256": index_manifest["config_sha256"],
        "corpus_size": selected_corpus,
        "strategy": selected_strategy,
    }
    if rerank_enabled:
        config_payload["reranker_model_sha256"] = model_fingerprint(
            Path(retrieval_settings["reranker"]["model_path"])
        )
    config_hash = hashlib.sha256(
        json.dumps(config_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    suffix = _run_suffix(split, sample)
    run_name = str(experiment["name"]) if not suffix else f"{experiment['name']}-{suffix}"
    run_dir = results_root / "runs" / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    predictions_path = run_dir / "predictions.jsonl"
    metrics_path = run_dir / "metrics.json"

    if resume and metrics_path.is_file():
        cached_metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        if cached_metrics.get("config_sha256") == config_hash:
            cached_rows = _read_predictions(predictions_path, config_hash)
            expected = len(questions) * len(backends)
            if len(cached_rows) == expected:
                return cached_metrics

    equivalence_map = _load_equivalence_map(data_root / "processed" / "equivalent_keys.json")
    predictions = _read_predictions(predictions_path, config_hash) if resume else {}
    started_at = datetime.now(UTC).isoformat()
    started = time.perf_counter()
    retrievers = {
        backend: Retriever(
            corpus_size=selected_corpus,
            strategy=selected_strategy,
            backend=backend,
            settings=settings,
            retrieval_settings=retrieval_settings,
            rerank=rerank_enabled,
            rrf_k=rrf_k,
            k_each=k_each,
            rerank_top_n=rerank_top_n,
        )
        for backend in backends
    }
    backend_seconds = {backend: 0.0 for backend in backends}
    try:
        for question in questions:
            qid = str(question["qid"])
            for backend, retriever in retrievers.items():
                key = (qid, backend)
                if key in predictions:
                    backend_seconds[backend] += float(
                        predictions[key].get("retrieval_seconds", 0.0)
                    )
                    continue
                query_started = time.perf_counter()
                ranked = retriever.search(
                    str(question["text"]),
                    top_k=max(top_k),
                    chunk_candidates=int(experiment["chunk_candidates"]),
                )
                retrieval_seconds = time.perf_counter() - query_started
                backend_seconds[backend] += retrieval_seconds
                gold = [
                    (str(label["law_key"]), str(label["article_id"])) for label in question["gold"]
                ]
                ranked_keys = [(str(row["law_key"]), str(row["article_id"])) for row in ranked]
                predictions[key] = {
                    "qid": qid,
                    "backend": backend,
                    "query": str(question["text"]),
                    "gold": [
                        {"law_key": law_key, "article_id": article_id}
                        for law_key, article_id in gold
                    ],
                    "retrieved": ranked,
                    "metrics": query_metrics(
                        ranked_keys,
                        gold,
                        equivalence_map,
                        ks=top_k,
                    ),
                    "retrieval_seconds": retrieval_seconds,
                    "config_sha256": config_hash,
                }
            _save_predictions(predictions_path, list(predictions.values()))
    finally:
        for retriever in retrievers.values():
            retriever.close()

    by_backend = {
        backend: aggregate_metrics(
            [predictions[(str(question["qid"]), backend)]["metrics"] for question in questions]
        )
        for backend in backends
    }
    result = {
        "experiment": str(experiment["name"]),
        "split": split,
        "corpus_size": selected_corpus,
        "strategy": selected_strategy,
        "query_count": len(questions),
        "sample": sample,
        "config_sha256": config_hash,
        "backends": backends,
        "by_backend": by_backend,
    }
    _write_json(metrics_path, result)
    config_snapshot = {
        **experiment,
        "split": split,
        "sample": sample,
        "corpus_size": selected_corpus,
        "strategy": selected_strategy,
        "gguf_file": gguf_file_info(
            Path(settings["paths"]["models"]) / "llm",
            str(settings["generation"]["llm_gguf"]),
        ),
        "config_sha256": config_hash,
    }
    config_snapshot_path = run_dir / "config.yaml"
    config_snapshot_path.write_text(
        yaml.safe_dump(config_snapshot, allow_unicode=True, sort_keys=True),
        encoding="utf-8",
    )
    _write_json(
        run_dir / "timing.json",
        {
            "started_at": started_at,
            "duration_seconds": time.perf_counter() - started,
            "backend_seconds": backend_seconds,
            "per_query_seconds": {
                backend: _latency_summary(
                    [
                        float(predictions[(str(question["qid"]), backend)]["retrieval_seconds"])
                        for question in questions
                    ]
                )
                for backend in backends
            },
        },
    )
    return result
