"""Focused tests for legal-key normalization and source-file validation."""

import pytest

from legalrag.data.download import verify_local_dataset
from legalrag.data.parse_corpus import fold


def test_fold_maps_vietnamese_law_identifiers() -> None:
    assert fold("155/2020/NĐ-CP") == "155/2020/nd-cp"


def test_missing_local_source_files_are_reported(tmp_path) -> None:
    with pytest.raises(FileNotFoundError, match="network retrieval is not performed"):
        verify_local_dataset(tmp_path)


def test_find_flat_huggingface_dataset_layout(tmp_path) -> None:
    dataset_root = tmp_path / "zalo-ai-legal-text-retrieval-vn"
    for relative in (
        "corpus.jsonl",
        "queries.jsonl",
        "qrels/train.jsonl",
        "qrels/test.jsonl",
    ):
        source = dataset_root / relative
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text("", encoding="utf-8")

    assert verify_local_dataset(tmp_path) == dataset_root
