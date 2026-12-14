import json

import pytest

import legalrag.api.main as api
from legalrag.config import Settings


def test_calibration_hash_mismatch_fails_clearly(tmp_path, monkeypatch) -> None:
    data = tmp_path / "data"
    (data / "processed").mkdir(parents=True)
    (data / "processed" / "questions_dev.jsonl").write_text("{}", encoding="utf-8")
    (data / "processed" / "oos_questions.jsonl").write_text("{}", encoding="utf-8")
    index = tmp_path / "index"
    index.mkdir()
    (index / "calibration.json").write_text(
        json.dumps(
            {
                "tau": 0.58,
                "config_sha256": "stale",
                "gguf_file": {"name": "local.gguf", "size_bytes": 100},
                "calibration_splits": ["dev", "oos_cal"],
                "created_at": "2026-12-14",
            }
        ),
        encoding="utf-8",
    )
    settings = Settings(
        profile="cpu",
        values={
            "paths": {"data": str(data), "index": str(index), "models": str(tmp_path / "models")},
            "generation": {"llm_gguf": "local.gguf"},
        },
    )
    monkeypatch.setattr(api, "calibration_fingerprint", lambda *args, **kwargs: "current")
    monkeypatch.setattr(api, "sha256_file", lambda _: "saved-hash")

    with pytest.raises(RuntimeError, match="Calibration hash mismatch"):
        api._validate_calibration(
            settings,
            {"reranker": {"top_n": 10}},
            {},
        )
