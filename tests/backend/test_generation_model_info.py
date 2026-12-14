from pathlib import Path

import pytest

from legalrag.generation.model_info import gguf_file_info


def test_gguf_file_info_reports_verified_filename_and_size(tmp_path: Path) -> None:
    model = tmp_path / "qwen2.5-3b-instruct-q4_k_m.gguf"
    model.write_bytes(b"gguf")

    assert gguf_file_info(tmp_path, model.name) == {
        "name": model.name,
        "size_bytes": 4,
    }


def test_gguf_file_info_rejects_missing_or_non_gguf_file(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="GGUF filename"):
        gguf_file_info(tmp_path, "model.bin")
    with pytest.raises(FileNotFoundError, match="unavailable"):
        gguf_file_info(tmp_path, "missing.gguf")
