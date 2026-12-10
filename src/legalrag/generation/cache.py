"""Disk-backed cache for deterministic, non-streaming model calls."""

from __future__ import annotations

import hashlib
import inspect
import json
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import Any, TypeVar, cast

from diskcache import Cache

F = TypeVar("F", bound=Callable[..., Any])
_cache: Cache | None = None
_enabled = False
_MISSING = object()


def configure_cache(directory: str | Path, enabled: bool = True) -> None:
    """Configure the process-wide cache from application settings."""
    global _cache, _enabled
    if _cache is not None:
        _cache.close()
        _cache = None
    _enabled = enabled
    if enabled:
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=True)
        _cache = Cache(str(path))


def cached(namespace: str) -> Callable[[F], F]:
    """Cache function results by namespace, callable, positional, and keyword arguments."""

    def decorate(function: F) -> F:
        signature = inspect.signature(function)

        @wraps(function)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if (
                not _enabled
                or _cache is None
                or signature.bind_partial(*args, **kwargs).arguments.get("stream") is True
            ):
                return function(*args, **kwargs)
            payload = json.dumps(
                [namespace, function.__module__, function.__qualname__, args, kwargs],
                ensure_ascii=False,
                sort_keys=True,
                default=repr,
                separators=(",", ":"),
            )
            key = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            cached_value = _cache.get(key, default=_MISSING)
            if cached_value is not _MISSING:
                return cached_value
            result = function(*args, **kwargs)
            _cache.set(key, result)
            return result

        return cast(F, wrapper)

    return decorate
