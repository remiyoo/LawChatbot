import importlib.util
import json
import os
from pathlib import Path

import pytest
import yaml

from legalrag.generation import calibration as calibration_module

scope_path = Path(__file__).resolve().parents[2] / "scripts" / "prepare_day4_scope.py"
scope_spec = importlib.util.spec_from_file_location("prepare_day4_scope", scope_path)
assert scope_spec is not None and scope_spec.loader is not None
scope = importlib.util.module_from_spec(scope_spec)
scope_spec.loader.exec_module(scope)


@pytest.fixture
def migration_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    monkeypatch.setattr(calibration_module, "model_fingerprint", lambda _: "fixture-model")
    root = tmp_path
    processed = root / "data" / "processed"
    index = root / "index" / "small" / "structure"
    results = root / "results" / "calibration"
    processed.mkdir(parents=True)
    index.mkdir(parents=True)
    results.mkdir(parents=True)
    retrieval_settings = {
        "embedding": {"model_path": "/models/embed", "batch_size": 4},
        "chunking": {"strategy": "structure", "max_tokens": 512},
        "rerank_candidate_mode": "chunk_top10",
        "reranker": {
            "model_path": "/models/rerank",
            "max_length": 384,
            "batch_size": 2,
            "top_n": 10,
        },
    }
    manifest = {
        "corpus_size": "small",
        "strategy": "structure",
        "chunk_sha256": "fixture-chunks",
        "config_sha256": "fixture-index-config",
    }
    (root / "configs").mkdir()
    (root / "configs" / "retrieval.yaml").write_text(
        yaml.safe_dump(retrieval_settings), encoding="utf-8"
    )
    (index / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    dev = [{"qid": "dev-1", "text": "dev fixture"}]
    oos = [{"qid": "oos-1", "kind": "off_topic", "text": "oos fixture", "oos_split": "cal"}]
    scope.write_jsonl(processed / "questions_dev.jsonl", dev)
    scope.write_jsonl(processed / "oos_questions.jsonl", oos)
    dev_sha256 = scope.sha256_file(processed / "questions_dev.jsonl")
    historical_settings = dict(retrieval_settings)
    historical_settings.pop("rerank_candidate_mode")
    source_fingerprint = calibration_module.calibration_fingerprint(
        historical_settings,
        manifest,
        dev_sha256=dev_sha256,
        oos_sha256=scope.T09_OOS_SHA256,
        rerank_top_n=10,
    )
    predictions = [
        {
            "split": "dev",
            "qid": "dev-1",
            "kind": "answerable",
            "answerable": True,
            "score": 0.9,
            "config_sha256": source_fingerprint,
        },
        {
            "split": "oos",
            "qid": "oos-1",
            "kind": "off_topic",
            "answerable": False,
            "score": 0.2,
            "config_sha256": source_fingerprint,
        },
    ]
    scope.write_jsonl(results / "predictions.jsonl", predictions)
    original = {
        "tau": 0.58,
        "config_sha256": source_fingerprint,
        "data_sha256": {"dev": dev_sha256, "oos": scope.T09_OOS_SHA256},
        "metrics": {"threshold": 0.58, "answerable_count": 1, "true_positive": 1},
    }
    (root / "index" / "calibration.json").write_text(json.dumps(original), encoding="utf-8")
    (results / "metrics.json").write_text(json.dumps(original), encoding="utf-8")
    return {
        "root": root,
        "settings": retrieval_settings,
        "manifest": manifest,
        "dev": dev,
        "oos": oos,
        "predictions": predictions,
        "source_fingerprint": source_fingerprint,
        "calibration": root / "index" / "calibration.json",
        "metrics": results / "metrics.json",
        "predictions_path": results / "predictions.jsonl",
    }


def test_oos_sha256_is_part_of_calibration_fingerprint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(calibration_module, "model_fingerprint", lambda _: "fixture-model")
    settings = {"reranker": {"model_path": "/models/rerank", "top_n": 10}}
    manifest = {
        "corpus_size": "small",
        "strategy": "structure",
        "chunk_sha256": "chunks",
        "config_sha256": "index-config",
    }

    before = calibration_module.calibration_fingerprint(
        settings,
        manifest,
        dev_sha256="dev",
        oos_sha256="oos-before",
        rerank_top_n=10,
    )
    after = calibration_module.calibration_fingerprint(
        settings,
        manifest,
        dev_sha256="dev",
        oos_sha256="oos-after",
        rerank_top_n=10,
    )

    assert before != after


def test_metadata_migration_refuses_host_platform(
    migration_fixture: dict[str, object],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(scope.os, "name", "nt")

    with pytest.raises(RuntimeError, match="Linux tools container"):
        scope.migrate_calibration_artifacts(migration_fixture["root"])


def test_metadata_migration_preserves_scores_tau_and_metrics(
    migration_fixture: dict[str, object],
) -> None:
    fixture = migration_fixture
    root = fixture["root"]
    predictions_path = fixture["predictions_path"]
    predictions_hash = scope.sha256_file(predictions_path)
    expected = calibration_module.calibration_fingerprint(
        fixture["settings"],
        fixture["manifest"],
        dev_sha256=scope.sha256_file(root / "data" / "processed" / "questions_dev.jsonl"),
        oos_sha256=scope.sha256_file(root / "data" / "processed" / "oos_questions.jsonl"),
        rerank_top_n=10,
    )

    result = scope.migrate_calibration_artifacts(
        root,
        expected_current_fingerprint=expected,
    )

    calibration = json.loads(fixture["calibration"].read_text(encoding="utf-8"))
    metrics = json.loads(fixture["metrics"].read_text(encoding="utf-8"))
    assert result == expected
    assert calibration == metrics
    assert calibration["config_sha256"] == expected
    assert (
        calibration["provenance"]["fingerprint_migration"]["source_predictions_config_sha256"]
        == fixture["source_fingerprint"]
    )
    assert calibration["tau"] == 0.58
    assert calibration["metrics"] == {
        "threshold": 0.58,
        "answerable_count": 1,
        "true_positive": 1,
    }
    assert scope.sha256_file(predictions_path) == predictions_hash


def test_unapproved_retrieval_change_refuses_migration(
    migration_fixture: dict[str, object],
) -> None:
    fixture = migration_fixture
    calibration_before = fixture["calibration"].read_bytes()
    metrics_before = fixture["metrics"].read_bytes()
    settings = fixture["settings"]
    settings["reranker"]["max_length"] = 385
    (fixture["root"] / "configs" / "retrieval.yaml").write_text(
        yaml.safe_dump(settings), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="provenance"):
        scope.migrate_calibration_artifacts(fixture["root"])

    assert fixture["calibration"].read_bytes() == calibration_before
    assert fixture["metrics"].read_bytes() == metrics_before


def test_calibration_pair_write_rolls_back_on_second_replace_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calibration_path = tmp_path / "index" / "calibration.json"
    metrics_path = tmp_path / "results" / "metrics.json"
    calibration_path.parent.mkdir()
    metrics_path.parent.mkdir()
    calibration_path.write_bytes(b"old-calibration")
    metrics_path.write_bytes(b"old-metrics")
    real_replace = os.replace
    fail_once = True

    def replace(source, destination):
        nonlocal fail_once
        if Path(destination) == metrics_path and fail_once:
            fail_once = False
            raise OSError("fixture second write failure")
        real_replace(source, destination)

    monkeypatch.setattr(scope.os, "replace", replace)
    with pytest.raises(OSError, match="fixture second write failure"):
        scope._write_calibration_pair_atomically(
            calibration_path,
            metrics_path,
            {"tau": 0.58},
        )

    assert calibration_path.read_bytes() == b"old-calibration"
    assert metrics_path.read_bytes() == b"old-metrics"
