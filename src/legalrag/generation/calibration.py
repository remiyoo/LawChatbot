"""Refusal-threshold selection and retrieval-configuration fingerprinting."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from legalrag.retrieval.reranker import model_fingerprint


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def calibration_fingerprint(
    retrieval_settings: dict[str, Any],
    index_manifest: dict[str, Any],
    *,
    dev_sha256: str,
    oos_sha256: str,
    rerank_top_n: int,
    chunk_candidates: int = 100,
    rrf_k: int = 60,
    k_each: int = 50,
) -> str:
    reranker_path = Path(retrieval_settings["reranker"]["model_path"])
    payload = {
        "retrieval_settings": retrieval_settings,
        "index": {
            "corpus_size": index_manifest["corpus_size"],
            "strategy": index_manifest["strategy"],
            "chunk_sha256": index_manifest["chunk_sha256"],
            "config_sha256": index_manifest["config_sha256"],
        },
        "reranker_model_sha256": model_fingerprint(reranker_path),
        "dev_sha256": dev_sha256,
        "oos_sha256": oos_sha256,
        "corpus_size": "small",
        "strategy": "structure",
        "backend": "hybrid",
        "rerank": True,
        "rerank_top_n": rerank_top_n,
        "chunk_candidates": chunk_candidates,
        "rrf_k": rrf_k,
        "k_each": k_each,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def calibrate_threshold(
    scores: list[float],
    answerable: list[bool],
    *,
    recall_floor: float = 0.9,
) -> dict[str, float | int]:
    """Choose the highest threshold among max-F1 candidates meeting the recall floor."""
    if len(scores) != len(answerable) or not scores:
        raise ValueError("Calibration requires equal, non-empty score and label lists.")
    if not math.isfinite(recall_floor) or not 0 <= recall_floor <= 1:
        raise ValueError("recall_floor must be between zero and one.")
    if not any(answerable) or all(answerable):
        raise ValueError("Calibration requires both answerable and OOS examples.")
    if any(not math.isfinite(score) or not 0 <= score <= 1 for score in scores):
        raise ValueError("Calibration scores must be finite and between zero and one.")

    answerable_count = sum(answerable)
    oos_count = len(answerable) - answerable_count
    best: dict[str, float | int] | None = None
    for step in range(101):
        threshold = step / 100
        predicted_answerable = [score >= threshold for score in scores]
        true_positive = sum(
            label and prediction
            for label, prediction in zip(answerable, predicted_answerable, strict=True)
        )
        false_positive = sum(
            not label and prediction
            for label, prediction in zip(answerable, predicted_answerable, strict=True)
        )
        false_negative = answerable_count - true_positive
        true_negative = oos_count - false_positive
        recall = true_positive / answerable_count
        if recall < recall_floor:
            continue
        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0.0
        )
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        result: dict[str, float | int] = {
            "threshold": threshold,
            "precision_answerable": precision,
            "recall_answerable": recall,
            "f1_answerable": f1,
            "oos_rejection_rate": true_negative / oos_count,
            "answerable_count": answerable_count,
            "oos_count": oos_count,
            "true_positive": true_positive,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "true_negative": true_negative,
            "recall_floor": recall_floor,
        }
        if (
            best is None
            or f1 > float(best["f1_answerable"])
            or (f1 == float(best["f1_answerable"]) and threshold > float(best["threshold"]))
        ):
            best = result
    if best is None:
        raise ValueError("No threshold satisfies the answerable-recall constraint.")
    return best
