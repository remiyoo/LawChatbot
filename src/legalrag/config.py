"""Load and validate application settings."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml

_VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")
_REQUIRED = (
    "seed",
    "device",
    "paths.data",
    "paths.models",
    "cache.enabled",
    "cache.directory",
    "models.embedding",
    "models.reranker",
    "generation.llm_gguf",
)


@dataclass(frozen=True)
class Settings:
    """Immutable view of the merged application configuration."""

    profile: str
    values: Mapping[str, Any]

    def __getitem__(self, key: str) -> Any:
        return self.values[key]


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as file:
            data = yaml.safe_load(file)
    except OSError as exc:
        raise ValueError(f"Unable to read configuration file '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise TypeError(f"Configuration file '{path}' must contain a YAML mapping.")
    return data


def _merge(base: dict[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def _interpolate(value: Any, env: Mapping[str, str]) -> Any:
    if isinstance(value, dict):
        return {key: _interpolate(item, env) for key, item in value.items()}
    if isinstance(value, list):
        return [_interpolate(item, env) for item in value]
    if not isinstance(value, str):
        return value

    def replace(match: re.Match[str]) -> str:
        name, fallback = match.groups()
        if name in env:
            return env[name]
        if fallback is not None:
            return fallback
        raise ValueError(f"Required environment variable '{name}' is not set.")

    return _VARIABLE.sub(replace, value)


def _parse_env_value(value: str) -> Any:
    return yaml.safe_load(value)


def _apply_environment(config: dict[str, Any], env: Mapping[str, str]) -> dict[str, Any]:
    result = dict(config)
    for name, value in env.items():
        if not name.startswith("LEGALRAG__"):
            continue
        keys = [part.lower() for part in name.removeprefix("LEGALRAG__").split("__")]
        target = result
        for key in keys[:-1]:
            child = target.setdefault(key, {})
            if not isinstance(child, dict):
                raise TypeError(f"Cannot apply '{name}': '{key}' is not a mapping.")
            target = child
        target[keys[-1]] = _parse_env_value(value)
    return result


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _get_path(config: Mapping[str, Any], path: str) -> Any:
    value: Any = config
    for key in path.split("."):
        if not isinstance(value, Mapping) or key not in value:
            raise KeyError(path)
        value = value[key]
    return value


def load_settings(
    default_path: str | Path = "configs/default.yaml",
    profile_path: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> Settings:
    """Merge defaults, a selected profile, and environment overrides."""
    environment = os.environ if env is None else env
    path = Path(default_path)
    config = _read_yaml(path)
    profile = environment.get("PROFILE", str(config.get("profile", "cpu")))
    selected_profile = (
        Path(profile_path)
        if profile_path is not None
        else path.parent / "profiles" / f"{profile}.yaml"
    )
    if selected_profile.is_file():
        config = _merge(config, _read_yaml(selected_profile))
    config = _interpolate(config, environment)
    config = _apply_environment(config, environment)
    config["profile"] = profile

    missing: list[str] = []
    for key in _REQUIRED:
        try:
            _get_path(config, key)
        except KeyError:
            missing.append(key)
    if missing:
        raise ValueError("Missing required configuration keys: " + ", ".join(missing))
    if config["device"] != "cpu":
        raise ValueError("This project is configured for CPU only; 'device' must be 'cpu'.")
    if not isinstance(config["cache"]["enabled"], bool):
        raise TypeError("Configuration key 'cache.enabled' must be a boolean.")

    return Settings(profile=profile, values=_freeze(config))


def dump(settings: Settings, output_path: str | Path) -> None:
    """Write the resolved configuration to a YAML file."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        yaml.safe_dump(_thaw(settings.values), file, allow_unicode=True, sort_keys=True)
