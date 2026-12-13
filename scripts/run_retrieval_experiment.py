"""Execute a configured retrieval experiment and record its Day 3 results."""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

import typer
import yaml

from legalrag.config import load_settings
from legalrag.evaluation.run_experiment import run_experiment
from legalrag.utils.io import read_jsonl


def _format_metric(value: float) -> str:
    if not math.isfinite(value):
        raise ValueError("Metrics must be finite.")
    return f"{value:.4f}"


def _metric_names(values: dict[str, float]) -> list[str]:
    metric_order = {"hit": 0, "recall": 1, "mrr": 2, "ndcg": 3}
    return sorted(
        values,
        key=lambda name: (
            metric_order[name.split("@", maxsplit=1)[0]],
            int(name.rsplit("@", maxsplit=1)[1]) if "@" in name else 0,
        ),
    )


def _format_table(
    heading: str,
    result_files: list[Path],
    rows: list[tuple[str, dict[str, float]]],
    query_count: int,
    row_details: list[dict[str, Any]] | None = None,
) -> str:
    metric_names = _metric_names(rows[0][1])
    lines = [
        heading,
        "",
        "Generated from "
        + ", ".join(f"`{result_file.as_posix()}`" for result_file in result_files)
        + f" ({query_count} queries; metrics rounded to four decimal places).",
        "",
    ]
    if row_details is not None:
        lines.extend(
            [
                (
                    "| Variant | corpus_size | articles | chunks | embedding | reranker | "
                    "rerank_top_n | seed | run date |"
                ),
                "| --- | --- | ---: | ---: | --- | --- | ---: | ---: | --- |",
            ]
        )
        for (label, _), details in zip(rows, row_details, strict=True):
            metadata = details["metadata"]
            lines.append(
                f"| {label} | {metadata['corpus_size']} | {metadata['article_count']} | "
                f"{metadata['chunk_count']} | {metadata['embedding_model']} | "
                f"{metadata['reranker_model']} ({'on' if metadata['rerank'] else 'off'}) | "
                f"{metadata['rerank_top_n']} | {metadata['seed']} | "
                f"{metadata['run_date']} |"
            )
        lines.append("")

    metric_columns: list[tuple[str, str | None]] = []
    for metric_name in metric_names:
        metric_columns.append((metric_name, None))
        if metric_name.startswith("hit@"):
            metric_columns.append((f"{metric_name} count/{query_count}", metric_name))
    headers = [name for name, _ in metric_columns]
    if row_details is not None:
        headers.extend(("mean/query (s)", "p95/query (s)"))
    lines.extend(
        [
            "| Variant | " + " | ".join(headers) + " |",
            "| --- | " + " | ".join("---:" for _ in headers) + " |",
        ]
    )
    for row_index, (label, values) in enumerate(rows):
        cells: list[str] = []
        for column_name, count_metric in metric_columns:
            if count_metric is None:
                cells.append(_format_metric(values[column_name]))
            else:
                cells.append(str(round(values[count_metric] * query_count)))
        if row_details is not None:
            latency = row_details[row_index]["latency"]
            cells.extend(
                (
                    _format_metric(float(latency["mean_seconds"])),
                    _format_metric(float(latency["p95_seconds"])),
                )
            )
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _replace_section(content: str, heading: str, section: str) -> str:
    if heading not in content:
        return content.rstrip() + "\n\n" + section + "\n"
    start = content.index(heading)
    next_heading = content.find("\n## ", start + len(heading))
    end = next_heading if next_heading != -1 else len(content)
    suffix = content[end:].lstrip("\n")
    if not section:
        return content[:start].rstrip() + ("\n" + suffix if suffix else "\n")
    return content[:start].rstrip() + "\n\n" + section + "\n" + suffix


def _read_metrics(results_root: Path, experiment_name: str) -> tuple[Path, dict[str, Any]] | None:
    metrics_path = results_root / "runs" / experiment_name / "metrics.json"
    if not metrics_path.is_file():
        return None
    result_path = Path("results") / "runs" / experiment_name / "metrics.json"
    return result_path, json.loads(metrics_path.read_text(encoding="utf-8"))


def _read_run_details(results_root: Path, experiment_name: str, backend: str) -> dict[str, Any]:
    run_dir = results_root / "runs" / experiment_name
    config = yaml.safe_load((run_dir / "config.yaml").read_text(encoding="utf-8"))
    timing_path = run_dir / "timing.json"
    timing = json.loads(timing_path.read_text(encoding="utf-8"))
    if "per_query_seconds" not in timing:
        from legalrag.evaluation.run_experiment import update_saved_timing

        timing = update_saved_timing(run_dir)

    corpus_size = str(config["corpus_size"])
    strategy = str(config["strategy"])
    result_parent = results_root.parent
    index_root = result_parent / "index" / corpus_size / strategy
    manifest = json.loads((index_root / "manifest.json").read_text(encoding="utf-8"))
    article_count = sum(
        1 for _ in read_jsonl(result_parent / "data" / corpus_size / "articles.jsonl")
    )
    retrieval = yaml.safe_load(
        (result_parent / "configs" / "retrieval.yaml").read_text(encoding="utf-8")
    )
    defaults = yaml.safe_load(
        (result_parent / "configs" / "default.yaml").read_text(encoding="utf-8")
    )
    metadata = {
        "corpus_size": corpus_size,
        "article_count": article_count,
        "chunk_count": int(manifest["chunk_count"]),
        "embedding_model": Path(retrieval["embedding"]["model_path"]).name,
        "reranker_model": Path(retrieval["reranker"]["model_path"]).name,
        "rerank": bool(config.get("rerank", False)),
        "rerank_top_n": int(config.get("rerank_top_n", retrieval["reranker"]["top_n"])),
        "seed": int(defaults["seed"]),
        "run_date": str(timing["started_at"])[:10],
    }
    metadata_path = run_dir / "run_metadata.json"
    metadata_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return {
        "metadata": metadata,
        "latency": timing["per_query_seconds"][backend],
    }


def _rerank_diagnosis(results_root: Path) -> str:
    runs_dir = results_root / "runs"
    off_predictions = {
        str(row["qid"]): row
        for row in read_jsonl(runs_dir / "e03_rerank_off" / "predictions.jsonl")
    }
    on_predictions = list(read_jsonl(runs_dir / "e03_rerank_on" / "predictions.jsonl"))
    if not off_predictions or not on_predictions:
        raise ValueError("E3 predictions are required to report rerank list diagnostics.")
    lengths = [len(row["retrieved"]) for row in on_predictions]
    transitions = Counter(
        (
            bool(off_predictions[str(row["qid"])]["metrics"]["hit@10"]),
            bool(row["metrics"]["hit@10"]),
        )
        for row in on_predictions
    )
    top_n = int(
        yaml.safe_load((runs_dir / "e03_rerank_on" / "config.yaml").read_text(encoding="utf-8"))[
            "rerank_top_n"
        ]
    )
    average_length = sum(lengths) / len(lengths)
    underfilled = sum(length < 10 for length in lengths)
    off_hits = sum(bool(row["metrics"]["hit@10"]) for row in off_predictions.values())
    on_hits = sum(bool(row["metrics"]["hit@10"]) for row in on_predictions)
    lost_hits = transitions[(True, False)]
    gained_hits = transitions[(False, True)]
    return "\n".join(
        [
            "### E3 diagnosis (saved predictions; no rerun)",
            "",
            (
                f"- `rerank_top_n={top_n}` is applied to **chunks**, before article aggregation. "
                f"The resulting list averages {average_length:.4f} distinct articles; "
                f"{underfilled}/{len(lengths)} queries have fewer than 10, and "
                f"{len(lengths) - underfilled} have 10."
            ),
            (
                f"- hit@10 changes from {off_hits} to {on_hits} queries: {lost_hits} "
                f"previously-hit queries become misses and {gained_hits} go the other way."
            ),
            (
                "- The reranker scores only the first top-N fused chunks. Multiple selected chunks "
                "can belong to one article and collapse during aggregation; candidates after the "
                "chunk cutoff are not used to refill the article list."
            ),
            (
                "- Proposed follow-up, **not applied or rerun pending approval**: form at least 10 "
                "distinct article candidates before reranking (and define the article-level score), "
                "then compare against this saved baseline."
            ),
            "",
        ]
    )


def _update_experiment_log(
    path: Path,
    metrics: dict[str, Any],
    results_root: Path,
) -> None:
    if metrics["split"] != "dev" or metrics.get("sample") is not None:
        return
    experiment_name = str(metrics["experiment"])
    section: str | None = None
    if experiment_name == "e01_bm25_dense_hybrid":
        rows = list(metrics["by_backend"].items())
        result_path = Path("results") / "runs" / experiment_name / "metrics.json"
        details = [_read_run_details(results_root, experiment_name, backend) for backend, _ in rows]
        section = _format_table(
            "## E1: BM25, dense và hybrid trên dev",
            [result_path],
            rows,
            int(metrics["query_count"]),
            details,
        )
    elif experiment_name in {"e02_fixed", "e02_structure"}:
        paired = [_read_metrics(results_root, name) for name in ("e02_fixed", "e02_structure")]
        if all(result is not None for result in paired):
            valid_results = [result for result in paired if result is not None]
            rows = [
                (str(result["strategy"]), result["by_backend"]["hybrid"])
                for _, result in valid_results
            ]
            details = [
                _read_run_details(
                    results_root,
                    str(result["experiment"]),
                    "hybrid",
                )
                for _, result in valid_results
            ]
            section = _format_table(
                "## E2: fixed so với structure trên dev (hybrid, không rerank)",
                [result_path for result_path, _ in valid_results],
                rows,
                min(int(result["query_count"]) for _, result in valid_results),
                details,
            )
    elif experiment_name in {"e03_rerank_off", "e03_rerank_on"}:
        paired = [_read_metrics(results_root, name) for name in ("e03_rerank_off", "e03_rerank_on")]
        if all(result is not None for result in paired):
            valid_results = [result for result in paired if result is not None]
            rows = [
                (
                    "rerank_on" if result["experiment"].endswith("_on") else "rerank_off",
                    result["by_backend"]["hybrid"],
                )
                for _, result in valid_results
            ]
            details = [
                _read_run_details(
                    results_root,
                    str(result["experiment"]),
                    "hybrid",
                )
                for _, result in valid_results
            ]
            section = _format_table(
                "## E3: rerank bật/tắt trên dev (hybrid, structure)",
                [result_path for result_path, _ in valid_results],
                rows,
                min(int(result["query_count"]) for _, result in valid_results),
                details,
            )
            section += "\n\n" + _rerank_diagnosis(results_root)

    content = path.read_text(encoding="utf-8")
    if section is not None:
        heading = section.splitlines()[0]
        if experiment_name == "e01_bm25_dense_hybrid":
            content = _replace_section(content, "## E1: BM25 vs dense on dev", "")
        content = _replace_section(content, heading, section)

    e1_ready = _read_metrics(results_root, "e01_bm25_dense_hybrid") is not None
    e2_ready = all(_read_metrics(results_root, name) for name in ("e02_fixed", "e02_structure"))
    e3_ready = all(
        _read_metrics(results_root, name) for name in ("e03_rerank_off", "e03_rerank_on")
    )
    if e1_ready and e2_ready and e3_ready:
        summary = (
            "- T07: E1 (BM25/dense/hybrid), E2 (fixed/structure) và E3 (rerank bật/tắt) "
            "đã chạy trên dev; không chạy tập test."
        )
        old_summary = next(
            (line for line in content.splitlines() if line.startswith("- T07:")),
            None,
        )
        if old_summary is None:
            content = content.rstrip() + "\n\n" + summary + "\n"
        elif old_summary != summary:
            content = content.replace(old_summary, summary)
    path.write_text(content, encoding="utf-8")


def main(
    config: Path,
    split: str,
    sample: int | None,
    resume: bool,
    final: bool,
    corpus_size: str | None,
    strategy: str | None,
) -> None:
    settings = load_settings()
    metrics = run_experiment(
        config_path=config,
        split=split,
        sample=sample,
        resume=resume,
        final=final,
        corpus_size=corpus_size,
        strategy=strategy,
    )
    _update_experiment_log(
        Path("docs/experiment_log.md"),
        metrics,
        Path(settings["paths"]["results"]),
    )
    typer.echo(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    typer.run(main)
