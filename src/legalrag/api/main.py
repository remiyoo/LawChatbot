"""Minimal API application used by the local Docker stack."""

from fastapi import FastAPI

app = FastAPI(title="LawChatbot API")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report that the API process is responsive."""
    return {"status": "ok"}
