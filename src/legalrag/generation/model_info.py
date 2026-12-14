"""Resolve the local GGUF identity and the model name exposed by llama-server."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx


def gguf_file_info(model_dir: str | Path, filename: str) -> dict[str, str | int]:
    """Return the verified filename and size of a mounted GGUF file."""
    file_name = Path(filename).name
    if file_name != filename or not file_name.endswith(".gguf"):
        raise ValueError("The configured LLM model must be a GGUF filename.")
    path = Path(model_dir) / file_name
    if not path.is_file():
        raise FileNotFoundError(f"Configured GGUF file is unavailable: {path}")
    size_bytes = path.stat().st_size
    if size_bytes <= 0:
        raise ValueError(f"Configured GGUF file is empty: {path}")
    return {"name": file_name, "size_bytes": size_bytes}


def llama_server_model_name(base_url: str) -> str:
    """Read the automatically exposed model ID from llama-server."""
    url = f"{base_url.rstrip('/')}/models"
    response = httpx.get(url, timeout=5.0)
    response.raise_for_status()
    body: Any = response.json()
    if not isinstance(body, dict):
        raise TypeError("LLM model-list response must be a JSON object.")
    models = body.get("data")
    if not isinstance(models, list) or not models:
        raise ValueError("LLM model-list response contains no models.")
    model = models[0]
    if not isinstance(model, dict) or not isinstance(model.get("id"), str):
        raise TypeError("LLM model-list response has no string model ID.")
    model_name = model["id"].strip()
    if not model_name:
        raise ValueError("LLM model-list response has an empty model ID.")
    return model_name
