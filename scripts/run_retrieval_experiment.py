"""Execute a configured retrieval experiment and record its E1 results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import typer

from legalrag.config import load_settings
from legalrag.evaluation.run_experiment import run_experiment


def _format_metric(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


def _update_experiment_log(
    path: Path,
    metrics: dict[str, Any],
    run_dir: Path,
    results_root: Path,
) -> None:
    if (
        metrics["experiment"] != "e01_bm25_vs_dense"
        or metrics["split"] != "dev"
        or metrics.get("sample") is not None
    ):
        return
    heading = "## E1: BM25 vs dense on dev"
    metric_names = list(next(iter(metrics["by_backend"].values())))
    metric_order = {"hit": 0, "recall": 1, "mrr": 2, "ndcg": 3}
    metric_names.sort(
        key=lambda name: (
            metric_order[name.split("@", maxsplit=1)[0]],
            int(name.rsplit("@", maxsplit=1)[1]) if "@" in name else 0,
        )
    )
    result_path = (Path("results") / run_dir.relative_to(results_root) / "metrics.json").as_posix()
    lines = [
        (
            "- T06: BM25 and dense indexes built for small and tiny; tiny smoke and E1 dev completed; "
            "index timings are generated in `hardware_report.md`; official test was not run."
        ),
        "",
        heading,
        "",
        f"Generated from `{result_path}` ({metrics['query_count']} queries; no values rounded).",
        "",
        "| Backend | " + " | ".join(metric_names) + " |",
        "| --- | " + " | ".join("---:" for _ in metric_names) + " |",
    ]
    for backend, values in metrics["by_backend"].items():
        lines.append(
            "| "
            + backend
            + " | "
            + " | ".join(_format_metric(values[name]) for name in metric_names)
            + " |"
        )
    content = path.read_text(encoding="utf-8")
    if heading in content:
        start = content.index(heading)
        next_heading = content.find("\n## ", start + len(heading))
        content = (
            content[:start].rstrip() + "\n\n" + content[next_heading + 1 :]
            if next_heading != -1
            else content[:start].rstrip()
        )
    path.write_text(content.rstrip() + "\n\n" + "\n".join(lines) + "\n", encoding="utf-8")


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
    if sample is not None:
        suffix = f"{split}-sample-{sample}"
    elif split == "tiny":
        suffix = "tiny-smoke"
    elif split == "test":
        suffix = "test-final"
    else:
        suffix = ""
    run_name = str(metrics["experiment"]) if not suffix else f"{metrics['experiment']}-{suffix}"
    run_dir = Path(settings["paths"]["results"]) / "runs" / run_name
    _update_experiment_log(
        Path("docs/experiment_log.md"),
        metrics,
        run_dir,
        Path(settings["paths"]["results"]),
    )
    typer.echo(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    typer.run(main)
