from pathlib import Path

from fastapi.testclient import TestClient

from legalrag.api.main import app
from legalrag.config import load_settings


def test_config_exposes_resolved_gguf_and_application_metadata() -> None:
    settings = load_settings()
    gguf_path = Path(settings["paths"]["models"]) / "llm" / str(settings["generation"]["llm_gguf"])
    response = TestClient(app).get("/api/config")

    assert response.status_code == 200
    data = response.json()
    assert data["profile"] == "cpu"
    assert data["model"] == gguf_path.stem
    assert data["gguf_file"] == {
        "name": gguf_path.name,
        "size_bytes": gguf_path.stat().st_size,
    }
    assert data["corpus_label"] == "small"
    assert data["snapshot_year"] == 2021
    assert data["suggestions"] == []
