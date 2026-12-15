import copy
import json

import pytest

from legalrag.generation.calibration import calibration_fingerprint
from legalrag.retrieval.index import config_fingerprint, load_index_manifest


def _settings(tmp_path):
    embedding_model = tmp_path / "embedding"
    embedding_model.mkdir()
    (embedding_model / "config.json").write_text("{}", encoding="utf-8")
    (embedding_model / "model.safetensors").write_bytes(b"embedding")

    reranker_model = tmp_path / "reranker"
    reranker_model.mkdir()
    (reranker_model / "model.safetensors").write_bytes(b"reranker")

    settings = {
        "embedding": {
            "model_path": str(embedding_model),
            "normalize_embeddings": True,
            "query_prefix": "query: ",
            "passage_prefix": "passage: ",
            "max_seq_length": 512,
            "batch_size": 32,
        },
        "chunking": {
            "strategy": "structure",
            "fixed_tokens": 512,
            "overlap_tokens": 64,
            "max_tokens": 512,
            "min_tokens": 128,
        },
        "rerank_candidate_mode": "chunk_top10",
        "reranker": {
            "model_path": str(reranker_model),
            "max_length": 384,
            "batch_size": 16,
            "top_n": 10,
        },
    }
    return settings, embedding_model


def test_candidate_mode_does_not_change_index_fingerprint(tmp_path):
    settings, model_path = _settings(tmp_path)
    declared = config_fingerprint(settings, model_path)
    undeclared = copy.deepcopy(settings)
    del undeclared["rerank_candidate_mode"]

    assert config_fingerprint(undeclared, model_path) == declared


def test_index_fingerprint_does_not_mutate_settings(tmp_path):
    settings, model_path = _settings(tmp_path)
    original = copy.deepcopy(settings)

    config_fingerprint(settings, model_path)

    assert settings == original


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("embedding", "max_seq_length", 256),
        ("chunking", "max_tokens", 384),
    ],
)
def test_index_relevant_settings_change_fingerprint(tmp_path, section, key, value):
    settings, model_path = _settings(tmp_path)
    changed = copy.deepcopy(settings)
    changed[section][key] = value

    assert config_fingerprint(changed, model_path) != config_fingerprint(settings, model_path)


@pytest.mark.parametrize("mode", [None, "chunk_top5", ""])
def test_unsupported_candidate_mode_is_rejected(tmp_path, mode):
    settings, model_path = _settings(tmp_path)
    settings["rerank_candidate_mode"] = mode

    with pytest.raises(ValueError, match="Unsupported rerank candidate mode"):
        config_fingerprint(settings, model_path)


def test_load_index_manifest_rejects_chunk_hash_mismatch(tmp_path):
    index_dir = tmp_path / "index" / "small" / "structure"
    index_dir.mkdir(parents=True)
    chunk_dir = tmp_path / "data" / "small"
    chunk_dir.mkdir(parents=True)
    (chunk_dir / "chunks_structure.jsonl").write_text(
        '{"chunk_id":"chunk-1"}\n',
        encoding="utf-8",
    )
    (index_dir / "manifest.json").write_text(
        json.dumps(
            {
                "corpus_size": "small",
                "strategy": "structure",
                "chunk_sha256": "invalid",
                "config_sha256": "unused",
            }
        ),
        encoding="utf-8",
    )
    settings = {"paths": {"data": str(tmp_path / "data"), "index": str(tmp_path / "index")}}

    with pytest.raises(ValueError, match="chunk input does not match"):
        load_index_manifest(
            corpus_size="small",
            strategy="structure",
            settings=settings,
            retrieval_settings={},
        )


def test_calibration_fingerprint_still_binds_mode_and_manifest_hash(tmp_path):
    settings, _ = _settings(tmp_path)
    manifest = {
        "corpus_size": "small",
        "strategy": "structure",
        "chunk_sha256": "a" * 64,
        "config_sha256": "b" * 64,
    }

    fingerprint = calibration_fingerprint(
        settings,
        manifest,
        dev_sha256="c" * 64,
        oos_sha256="d" * 64,
        rerank_top_n=10,
    )
    settings_without_mode = copy.deepcopy(settings)
    del settings_without_mode["rerank_candidate_mode"]
    fingerprint_without_mode = calibration_fingerprint(
        settings_without_mode,
        manifest,
        dev_sha256="c" * 64,
        oos_sha256="d" * 64,
        rerank_top_n=10,
    )
    changed_manifest = {**manifest, "config_sha256": "e" * 64}
    fingerprint_with_changed_manifest = calibration_fingerprint(
        settings,
        changed_manifest,
        dev_sha256="c" * 64,
        oos_sha256="d" * 64,
        rerank_top_n=10,
    )

    assert fingerprint != fingerprint_without_mode
    assert fingerprint != fingerprint_with_changed_manifest
