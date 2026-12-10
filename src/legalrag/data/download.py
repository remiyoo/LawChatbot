"""Validate locally staged source files without making network requests."""

from __future__ import annotations

from pathlib import Path

REQUIRED_FILES = (
    Path("corpus.jsonl"),
    Path("queries.jsonl"),
    Path("qrels/train.jsonl"),
    Path("qrels/test.jsonl"),
)


def verify_local_dataset(data_root: str | Path = "data") -> Path:
    """Find a complete locally staged dataset without making network requests."""
    root = Path(data_root)
    candidates = (root / "zalo-ai-legal-text-retrieval-vn", root / "raw", root)
    for candidate in candidates:
        for source_root in (candidate, candidate / "raw"):
            if all((source_root / relative).is_file() for relative in REQUIRED_FILES):
                return source_root
    dataset_root = root / "zalo-ai-legal-text-retrieval-vn"
    expected = "\n".join(
        f"- {candidate / relative}"
        for candidate in (root, dataset_root)
        for relative in REQUIRED_FILES
    )
    raise FileNotFoundError(
        "The local dataset is incomplete; network retrieval is not performed by this task. "
        "Place the complete file set directly under the data root or dataset directory "
        "(or in either directory's raw/ subdirectory):\n" + expected
    )
