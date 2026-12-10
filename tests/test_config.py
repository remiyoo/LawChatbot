"""Configuration merge and validation tests."""

from pathlib import Path

import pytest

from legalrag.config import load_settings


def test_profile_then_environment_override(tmp_path: Path) -> None:
    config_dir = tmp_path / "configs"
    profiles = config_dir / "profiles"
    profiles.mkdir(parents=True)
    default = config_dir / "default.yaml"
    default.write_text(
        "profile: cpu\n"
        "seed: 42\n"
        "device: cuda\n"
        "paths: {data: /data, models: /models}\n"
        "cache: {enabled: true, directory: /cache}\n"
        "models: {embedding: /embed, reranker: /rerank}\n"
        "generation: {llm_gguf: model.gguf}\n",
        encoding="utf-8",
    )
    (profiles / "cpu.yaml").write_text("device: cpu\ncache: {enabled: true}\n", encoding="utf-8")

    settings = load_settings(
        default,
        env={"PROFILE": "cpu", "LEGALRAG__CACHE__ENABLED": "false"},
    )

    assert settings["device"] == "cpu"
    assert settings["cache"]["enabled"] is False


def test_missing_required_configuration_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "default.yaml"
    path.write_text("profile: cpu\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Missing required configuration keys"):
        load_settings(path, env={"PROFILE": "cpu"})


def test_non_cpu_device_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "default.yaml"
    path.write_text(
        "profile: cpu\n"
        "seed: 42\n"
        "device: cuda\n"
        "paths: {data: /data, models: /models}\n"
        "cache: {enabled: true, directory: /cache}\n"
        "models: {embedding: /embed, reranker: /rerank}\n"
        "generation: {llm_gguf: model.gguf}\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="CPU only"):
        load_settings(path, env={"PROFILE": "cpu"})
