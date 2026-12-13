"""Build and record one small/tiny retrieval index."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import typer
import yaml

from legalrag.config import load_settings
from legalrag.retrieval.index import build_index


def _update_results(results_path: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    if results_path.is_file():
        results = json.loads(results_path.read_text(encoding="utf-8"))
    else:
        results = {"builds": {}}
    key = f"{manifest['corpus_size']}/{manifest['strategy']}"
    build = {
        field: manifest[field]
        for field in (
            "corpus_size",
            "strategy",
            "chunk_count",
            "build_seconds",
            "cache_hits",
            "cache_misses",
        )
    }
    if key not in results["builds"]:
        results["builds"][key] = build
    elif not manifest["resumed"]:
        results.setdefault("rebuilds", {})[key] = build
    results_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = results_path.with_suffix(results_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(results_path)
    return results


def _update_hardware_report(path: Path, results: dict[str, Any]) -> None:
    heading = "## Index measurements"
    lines = [
        heading,
        "",
        "Values below are generated from `results/index_benchmark.json`.",
        "",
    ]
    for key, build in sorted(results["builds"].items()):
        lines.append(
            f"- {key}: {build['build_seconds']} seconds; {build['chunk_count']} chunks; "
            f"{build['cache_hits']} cache hits; {build['cache_misses']} cache misses."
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
    insertion = content.find("\n## Decisions")
    if insertion == -1:
        content = content.rstrip() + "\n\n" + "\n".join(lines) + "\n"
    else:
        content = (
            content[:insertion].rstrip()
            + "\n\n"
            + "\n".join(lines)
            + "\n\n"
            + content[insertion + 1 :]
        )
    path.write_text(content, encoding="utf-8")


def main(corpus_size: str, strategy: str | None, resume: bool) -> None:
    if corpus_size not in {"small", "tiny"}:
        raise typer.BadParameter("Choose corpus_size small or tiny.")
    settings = load_settings()
    retrieval_path = Path("configs/retrieval.yaml")
    with retrieval_path.open(encoding="utf-8") as file:
        retrieval_settings = yaml.safe_load(file)
    if not isinstance(retrieval_settings, dict):
        raise TypeError("configs/retrieval.yaml must contain a YAML mapping.")
    selected_strategy = strategy or str(retrieval_settings["chunking"]["strategy"])
    manifest = build_index(
        corpus_size=corpus_size,
        strategy=selected_strategy,
        resume=resume,
        settings=settings,
        retrieval_settings=retrieval_settings,
    )
    results = _update_results(
        Path(settings["paths"]["results"]) / "index_benchmark.json",
        manifest,
    )
    _update_hardware_report(Path("docs/hardware_report.md"), results)
    typer.echo(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    typer.run(main)
