"""Calibrate the single reranked refusal threshold from dev and OOS retrieval scores."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import typer
import yaml

from legalrag.config import load_settings
from legalrag.generation.calibration import (
    calibrate_threshold,
    calibration_fingerprint,
    sha256_file,
)
from legalrag.generation.model_info import gguf_file_info
from legalrag.retrieval.index import load_index_manifest
from legalrag.retrieval.retriever import Retriever
from legalrag.utils.io import read_jsonl, write_jsonl


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _save_predictions(path: Path, rows: list[dict[str, Any]]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    write_jsonl(temporary, sorted(rows, key=lambda row: (row["split"], row["qid"])))
    temporary.replace(path)


def run_calibration() -> dict[str, Any]:
    settings = load_settings()
    data_root = Path(settings["paths"]["data"])
    index_root = Path(settings["paths"]["index"])
    results_root = Path(settings["paths"]["results"]) / "calibration"
    dev_path = data_root / "processed" / "questions_dev.jsonl"
    oos_path = data_root / "processed" / "oos_questions.jsonl"
    retrieval_path = Path("configs/retrieval.yaml")
    retrieval_settings = yaml.safe_load(retrieval_path.read_text(encoding="utf-8"))
    if not isinstance(retrieval_settings, dict):
        raise TypeError("Retrieval settings must be a YAML mapping.")
    if not dev_path.is_file() or not oos_path.is_file():
        raise FileNotFoundError("Both dev and OOS questions are required for calibration.")

    dev_questions = list(read_jsonl(dev_path))
    oos_questions = list(read_jsonl(oos_path))
    expected_dev_count = int(settings["split"]["dev_size"])
    if len(dev_questions) != expected_dev_count:
        raise ValueError(
            f"Calibration expected {expected_dev_count} dev questions; found {len(dev_questions)}."
        )
    if not oos_questions:
        raise ValueError("The OOS question file is empty.")
    allowed_oos_kinds = {"held_out_law", "off_topic"}
    unknown_kinds = {
        str(question.get("kind"))
        for question in oos_questions
        if question.get("kind") not in allowed_oos_kinds
    }
    if unknown_kinds:
        raise ValueError(f"OOS questions contain unsupported kinds: {sorted(unknown_kinds)}")

    _, manifest, _ = load_index_manifest(
        corpus_size="small",
        strategy="structure",
        settings=settings,
        retrieval_settings=retrieval_settings,
    )
    rerank_top_n = int(retrieval_settings["reranker"]["top_n"])
    dev_sha256 = sha256_file(dev_path)
    oos_sha256 = sha256_file(oos_path)
    config_sha256 = calibration_fingerprint(
        retrieval_settings,
        manifest,
        dev_sha256=dev_sha256,
        oos_sha256=oos_sha256,
        rerank_top_n=rerank_top_n,
    )

    queries = [
        {
            "split": "dev",
            "qid": str(question["qid"]),
            "text": str(question["text"]),
            "kind": "answerable",
            "answerable": True,
        }
        for question in dev_questions
    ] + [
        {
            "split": "oos",
            "qid": str(question["qid"]),
            "text": str(question["text"]),
            "kind": str(question["kind"]),
            "answerable": False,
        }
        for question in oos_questions
    ]
    predictions_path = results_root / "predictions.jsonl"
    cached: dict[tuple[str, str], dict[str, Any]] = {}
    if predictions_path.is_file():
        cached = {
            (str(row["split"]), str(row["qid"])): row
            for row in read_jsonl(predictions_path)
            if row.get("config_sha256") == config_sha256
        }
    predictions = dict(cached)
    pending = [query for query in queries if (query["split"], query["qid"]) not in cached]

    retriever: Retriever | None = None
    try:
        if pending:
            retriever = Retriever(
                corpus_size="small",
                strategy="structure",
                backend="hybrid",
                settings=settings,
                retrieval_settings=retrieval_settings,
                rerank=True,
                rrf_k=60,
                k_each=50,
                rerank_top_n=rerank_top_n,
            )
            for index, query in enumerate(pending, start=1):
                started = time.perf_counter()
                hits = retriever.search(
                    query["text"],
                    top_k=1,
                    chunk_candidates=100,
                )
                elapsed = time.perf_counter() - started
                if not hits:
                    raise RuntimeError(f"No retrieval result for calibration query {query['qid']}.")
                key = (query["split"], query["qid"])
                predictions[key] = {
                    "split": query["split"],
                    "qid": query["qid"],
                    "kind": query["kind"],
                    "answerable": query["answerable"],
                    "score": float(hits[0]["score"]),
                    "retrieval_seconds": elapsed,
                    "config_sha256": config_sha256,
                }
                _save_predictions(predictions_path, list(predictions.values()))
                if index % 10 == 0 or index == len(pending):
                    typer.echo(f"Calibration retrieval: {index}/{len(pending)} pending queries.")
    finally:
        if retriever is not None:
            retriever.close()

    ordered_predictions = [predictions[(query["split"], query["qid"])] for query in queries]
    threshold_metrics = calibrate_threshold(
        [float(row["score"]) for row in ordered_predictions],
        [bool(row["answerable"]) for row in ordered_predictions],
    )
    oos_counts = {
        kind: sum(row["kind"] == kind for row in ordered_predictions if row["split"] == "oos")
        for kind in sorted(allowed_oos_kinds)
    }
    result: dict[str, Any] = {
        "schema_version": 1,
        "created_at": datetime.now(UTC).isoformat(),
        "tau": threshold_metrics["threshold"],
        "config_sha256": config_sha256,
        "gguf_file": gguf_file_info(
            Path(settings["paths"]["models"]) / "llm",
            str(settings["generation"]["llm_gguf"]),
        ),
        "data_sha256": {"dev": dev_sha256, "oos": oos_sha256},
        "retrieval": {
            "corpus_size": "small",
            "strategy": "structure",
            "backend": "hybrid",
            "rerank": True,
            "rerank_top_n_chunks": rerank_top_n,
            "chunk_candidates": 100,
            "rrf_k": 60,
            "k_each": 50,
            "index_chunk_sha256": manifest["chunk_sha256"],
        },
        "counts": {
            "dev_answerable": len(dev_questions),
            "oos_total": len(oos_questions),
            "oos_by_kind": oos_counts,
        },
        "metrics": threshold_metrics,
    }
    _write_json(results_root / "metrics.json", result)
    _write_json(index_root / "calibration.json", result)
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def main() -> None:
    run_calibration()


if __name__ == "__main__":
    main()
