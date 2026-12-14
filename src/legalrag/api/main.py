"""Minimal API application used by the local Docker stack."""

from pathlib import Path

from fastapi import FastAPI

from legalrag.config import load_settings
from legalrag.generation.model_info import gguf_file_info

app = FastAPI(title="LawChatbot API")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report that the API process is responsive."""
    return {"status": "ok"}


@app.get("/api/config")
def config() -> dict[str, object]:
    """Expose the resolved local model and application display settings."""
    settings = load_settings()
    gguf = gguf_file_info(
        Path(settings["paths"]["models"]) / "llm",
        str(settings["generation"]["llm_gguf"]),
    )
    return {
        "profile": settings.profile,
        "model": Path(str(gguf["name"])).stem,
        "gguf_file": gguf,
        "corpus_label": str(settings["app"]["corpus_label"]),
        "snapshot_year": int(settings["app"]["snapshot_year"]),
        "suggestions": list(settings["app"]["suggestions"]),
    }
