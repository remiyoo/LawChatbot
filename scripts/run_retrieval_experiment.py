"""Execute a configured retrieval experiment and record its Day 3 results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import typer

from legalrag.config import load_settings
from legalrag.evaluation.run_experiment import run_experiment


def _format_metric(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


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
) -> str:
    metric_names = _metric_names(rows[0][1])
    lines = [
        heading,
        "",
        "Generated from "
        + ", ".join(f"`{result_file.as_posix()}`" for result_file in result_files)
        + f" ({query_count} queries; no values rounded).",
        "",
        "| Variant | " + " | ".join(metric_names) + " |",
        "| --- | " + " | ".join("---:" for _ in metric_names) + " |",
    ]
    for label, values in rows:
        lines.append(
            f"| {label} | "
            + " | ".join(_format_metric(values[name]) for name in metric_names)
            + " |"
        )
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
        section = _format_table(
            "## E1: BM25, dense và hybrid trên dev",
            [result_path],
            rows,
            int(metrics["query_count"]),
        )
    elif experiment_name in {"e02_fixed", "e02_structure"}:
        paired = [_read_metrics(results_root, name) for name in ("e02_fixed", "e02_structure")]
        if all(result is not None for result in paired):
            valid_results = [result for result in paired if result is not None]
            rows = [
                (str(result["strategy"]), result["by_backend"]["hybrid"])
                for _, result in valid_results
            ]
            section = _format_table(
                "## E2: fixed so với structure trên dev (hybrid, không rerank)",
                [result_path for result_path, _ in valid_results],
                rows,
                min(int(result["query_count"]) for _, result in valid_results),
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
            section = _format_table(
                "## E3: rerank bật/tắt trên dev (hybrid, structure)",
                [result_path for result_path, _ in valid_results],
                rows,
                min(int(result["query_count"]) for _, result in valid_results),
            )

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
