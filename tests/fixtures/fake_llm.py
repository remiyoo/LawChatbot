"""Minimal deterministic OpenAI-compatible server for client tests."""

from __future__ import annotations

import asyncio
import json
from collections import Counter
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

app = FastAPI()
_request_counts: Counter[str] = Counter()


def _last_user_content(payload: dict[str, Any]) -> str:
    for message in reversed(payload.get("messages", [])):
        if message.get("role") == "user":
            return str(message.get("content", ""))
    return ""


def _content(payload: dict[str, Any], query: str) -> str:
    if payload.get("response_format") == {"type": "json_object"}:
        return json.dumps({"echo": query}, ensure_ascii=False)
    return f"fake response: {query}"


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/v1/models")
async def models() -> dict[str, Any]:
    return {"data": [{"id": "fake-model", "object": "model"}]}


@app.post("/__reset")
async def reset() -> dict[str, str]:
    _request_counts.clear()
    return {"status": "ok"}


@app.get("/__stats")
async def stats() -> dict[str, int]:
    return dict(_request_counts)


@app.post("/v1/chat/completions")
async def chat_completions(request: Request) -> Response:
    payload = await request.json()
    query = _last_user_content(payload)
    _request_counts[query] += 1
    if query.startswith("__delay__"):
        await asyncio.sleep(0.2)
    if query.startswith("__retry__") and _request_counts[query] == 1:
        return JSONResponse({"error": "temporary failure"}, status_code=503)

    content = _content(payload, query)
    if not payload.get("stream"):
        return JSONResponse(
            {
                "choices": [{"message": {"role": "assistant", "content": content}}],
                "model": payload.get("model", "fake-model"),
            }
        )

    async def events() -> AsyncIterator[str]:
        for start in range(0, len(content), 7):
            event = {"choices": [{"delta": {"content": content[start : start + 7]}}]}
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")
