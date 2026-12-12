"""Create deterministic chunks for a selected legal corpus subset."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import typer
import yaml

from legalrag.config import load_settings
from legalrag.data.chunking import chunk_article
from legalrag.utils.io import read_jsonl, write_jsonl


def _build(
    corpus_size: str,
    strategy: str,
    settings: Any,
    retrieval_settings: dict[str, Any],
) -> Path:
    corpus_path = Path(settings["paths"]["data"]) / corpus_size / "articles.jsonl"
    if not corpus_path.is_file():
        raise FileNotFoundError(f"Corpus subset not found: {corpus_path}")
    chunking = retrieval_settings["chunking"]
    generation = settings["generation"]
    if strategy == "fixed":
        max_tokens = int(chunking["fixed_tokens"])
        overlap_tokens = int(chunking["overlap_tokens"])
        min_tokens = 0
    else:
        max_tokens = int(chunking["max_tokens"])
        overlap_tokens = 0
        min_tokens = int(chunking["min_tokens"])

    output = Path(settings["paths"]["data"]) / corpus_size / f"chunks_{strategy}.jsonl"

    def chunks() -> Iterator[dict[str, Any]]:
        for article in read_jsonl(corpus_path):
            yield from chunk_article(
                article,
                strategy,
                max_tokens=max_tokens,
                overlap_tokens=overlap_tokens,
                min_tokens=min_tokens,
                chars_per_token=float(generation["chars_per_token"]),
            )

    write_jsonl(output, chunks())
    return output


def main(corpus_size: str, strategy: str) -> None:
    if corpus_size not in {"small", "tiny"}:
        raise typer.BadParameter("Choose corpus_size small or tiny.")
    if strategy not in {"fixed", "structure", "both"}:
        raise typer.BadParameter("Choose strategy fixed, structure, or both.")
    settings = load_settings()
    with Path("configs/retrieval.yaml").open(encoding="utf-8") as file:
        retrieval_settings = yaml.safe_load(file)
    if not isinstance(retrieval_settings, dict) or "chunking" not in retrieval_settings:
        raise ValueError("configs/retrieval.yaml must define the chunking settings.")
    strategies = ("fixed", "structure") if strategy == "both" else (strategy,)
    for selected in strategies:
        path = _build(corpus_size, selected, settings, retrieval_settings)
        typer.echo(f"Wrote {path}")
