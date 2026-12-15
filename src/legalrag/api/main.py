"""Local API for the legal question-answering application."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sse_starlette.sse import EventSourceResponse

from legalrag.api.db import Database
from legalrag.api.repository import Repository
from legalrag.config import Settings, load_settings
from legalrag.generation.answer import answer
from legalrag.generation.calibration import calibration_fingerprint, sha256_file
from legalrag.generation.llm_client import LLMClient
from legalrag.generation.model_info import gguf_file_info, llama_server_model_name
from legalrag.retrieval.retriever import Retriever

logger = logging.getLogger(__name__)
MAX_MESSAGE_LENGTH = 2000
GENERATION_TIMEOUT_SECONDS = 120


class ConversationCreate(BaseModel):
    mode: str = "qa"


class ConversationPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=80)
    mode: str | None = None


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: str | None = None
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    mode: str = "qa"


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    k: int = Field(default=5, ge=1, le=20)


def _read_retrieval_settings() -> dict[str, Any]:
    path = Path("configs/retrieval.yaml")
    with path.open(encoding="utf-8") as file:
        settings = yaml.safe_load(file)
    if not isinstance(settings, dict):
        raise TypeError("configs/retrieval.yaml must contain a mapping.")
    return settings


def _validate_calibration(
    settings: Settings,
    retrieval_settings: dict[str, Any],
    manifest: dict[str, Any],
) -> tuple[dict[str, Any], float]:
    calibration_path = Path(settings["paths"]["index"]) / "calibration.json"
    if not calibration_path.is_file():
        raise RuntimeError("Calibration is missing: index/calibration.json.")
    with calibration_path.open(encoding="utf-8") as file:
        calibration = json.load(file)
    required = {"tau", "config_sha256", "gguf_file", "calibration_splits", "created_at"}
    missing = required - calibration.keys()
    if missing:
        raise RuntimeError(f"Calibration metadata is missing: {', '.join(sorted(missing))}.")
    dev_path = Path(settings["paths"]["data"]) / "processed" / "questions_dev.jsonl"
    oos_path = Path(settings["paths"]["data"]) / "processed" / "oos_questions.jsonl"
    expected_hash = calibration_fingerprint(
        retrieval_settings,
        manifest,
        dev_sha256=sha256_file(dev_path),
        oos_sha256=sha256_file(oos_path),
        rerank_top_n=int(retrieval_settings["reranker"]["top_n"]),
    )
    if calibration["config_sha256"] != expected_hash:
        raise RuntimeError(
            "Calibration hash mismatch: index/retrieval/data configuration differs from "
            "the configuration used to calibrate tau; recalibrate before serving answers."
        )
    expected_gguf = gguf_file_info(
        Path(settings["paths"]["models"]) / "llm",
        str(settings["generation"]["llm_gguf"]),
    )
    if calibration["gguf_file"] != expected_gguf:
        raise RuntimeError(
            "Calibration GGUF metadata does not match the configured local model file."
        )
    tau = float(calibration["tau"])
    if not 0 <= tau <= 1:
        raise RuntimeError("Calibration tau must be in [0, 1].")
    return calibration, tau


@asynccontextmanager
async def lifespan(application: FastAPI):
    settings = load_settings()
    database = Database(os.environ.get("DB_PATH", "/app/var/app.db"))
    database.initialize()
    application.state.settings = settings
    application.state.repository = Repository(database)
    application.state.retriever = None
    application.state.index_state = (
        "loaded" if (Path(settings["paths"]["index"]) / "manifest.json").is_file() else "missing"
    )
    application.state.embed_state = "loading"
    application.state.rerank_state = "disabled"
    application.state.generation_semaphore = asyncio.Semaphore(
        int(os.environ.get("MAX_CONCURRENT_GENERATIONS", "1"))
    )
    yield
    retriever = getattr(application.state, "retriever", None)
    if retriever is not None:
        retriever.close()


app = FastAPI(title="LawChatbot API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_error_handler(_: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": "request_error", "message": str(exc.detail)}},
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "invalid_input",
                "message": "Request fields are missing or outside their allowed limits.",
            }
        },
    )


@app.exception_handler(Exception)
async def internal_error_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled API error", exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={
            "error": {"code": "internal_error", "message": "The request could not be completed."}
        },
    )


def _repository(request: Request) -> Repository:
    repository = getattr(request.app.state, "repository", None)
    if repository is None:
        raise HTTPException(503, "Database is not initialized.")
    return repository


def _load_runtime(request: Request) -> tuple[Retriever, dict[str, Any], float]:
    existing = getattr(request.app.state, "retriever", None)
    settings: Settings = request.app.state.settings
    retrieval_settings = _read_retrieval_settings()
    if existing is not None:
        manifest_path = Path(settings["paths"]["index"]) / "small" / "structure" / "manifest.json"
        with manifest_path.open(encoding="utf-8") as file:
            manifest = json.load(file)
        calibration, tau = _validate_calibration(settings, retrieval_settings, manifest)
        return existing, calibration, tau
    index_root = Path(settings["paths"]["index"])
    index_manifest = index_root / "small" / "structure" / "manifest.json"
    if not index_manifest.is_file():
        raise HTTPException(503, "Index is missing; build the small index before searching.")
    with index_manifest.open(encoding="utf-8") as file:
        manifest = json.load(file)
    calibration, tau = _validate_calibration(settings, retrieval_settings, manifest)
    retriever = Retriever(
        corpus_size="small",
        strategy="structure",
        backend="hybrid",
        settings=settings,
        retrieval_settings=retrieval_settings,
        rerank=bool(calibration["retrieval"]["rerank"]),
        rrf_k=int(calibration["retrieval"]["rrf_k"]),
        k_each=int(calibration["retrieval"]["k_each"]),
        rerank_top_n=int(retrieval_settings["reranker"]["top_n"]),
    )
    request.app.state.retriever = retriever
    request.app.state.embed_state = "loaded"
    request.app.state.rerank_state = "loaded" if calibration["retrieval"]["rerank"] else "disabled"
    return retriever, calibration, tau


async def _llm_available(base_url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(2.0, connect=1.0)) as client:
            response = await client.get(base_url.removesuffix("/v1") + "/health")
            return response.is_success
    except httpx.HTTPError:
        return False


def _source_payload(hit: dict[str, Any], rank: int) -> dict[str, Any]:
    return {
        "n": rank,
        "law_id": str(hit["law_id"]).upper(),
        "article_id": str(hit["article_id"]),
        "title": hit["title"],
        "text": hit["text"],
        "score": float(hit["score"]),
        "rank": rank,
        "law_year": hit.get("law_year"),
    }


@app.get("/api/health")
async def health(request: Request) -> dict[str, Any]:
    index_state = getattr(request.app.state, "index_state", "missing")
    base_url = os.environ.get("LLM_BASE_URL", "http://llm:8080/v1")
    llm_state = "up" if await _llm_available(base_url) else "down"
    if index_state != "loaded":
        status = "down"
    else:
        status = "ok" if llm_state == "up" else "degraded"
    return {
        "status": status,
        "llm": llm_state,
        "index": index_state,
        "embed": getattr(request.app.state, "embed_state", "loading"),
        "rerank": getattr(request.app.state, "rerank_state", "disabled"),
    }


@app.get("/api/config")
def config(request: Request) -> dict[str, Any]:
    settings: Settings = getattr(request.app.state, "settings", None) or load_settings()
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


@app.get("/api/conversations")
def list_conversations(request: Request) -> list[dict[str, Any]]:
    return _repository(request).list_conversations()


@app.post("/api/conversations", status_code=201)
def create_conversation(body: ConversationCreate, request: Request) -> dict[str, Any]:
    try:
        return _repository(request).create_conversation(body.mode)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/conversations/{conversation_id}")
def get_conversation(conversation_id: str, request: Request) -> dict[str, Any]:
    item = _repository(request).get_conversation(conversation_id)
    if item is None:
        raise HTTPException(404, "Conversation not found.")
    return item


@app.patch("/api/conversations/{conversation_id}")
def patch_conversation(
    conversation_id: str, body: ConversationPatch, request: Request
) -> dict[str, Any]:
    repository = _repository(request)
    if body.title is not None:
        item = repository.rename_conversation(conversation_id, body.title)
        if item is None:
            raise HTTPException(404, "Conversation not found.")
        return item
    if body.mode is not None:
        try:
            changed = repository.update_mode(conversation_id, body.mode)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not changed:
            raise HTTPException(404, "Conversation not found.")
    item = repository.get_conversation(conversation_id)
    if item is None:
        raise HTTPException(404, "Conversation not found.")
    return item


@app.delete("/api/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str, request: Request) -> None:
    if not _repository(request).delete_conversation(conversation_id):
        raise HTTPException(404, "Conversation not found.")


@app.post("/api/search")
def search(body: SearchRequest, request: Request) -> dict[str, Any]:
    retriever, _, _ = _load_runtime(request)
    started = time.perf_counter()
    hits, timings = retriever.search_with_timings(
        body.query.strip(), top_k=body.k, chunk_candidates=100
    )
    return {
        "hits": [_source_payload(hit, rank) for rank, hit in enumerate(hits, 1)],
        "timings": {**timings, "total_ms": (time.perf_counter() - started) * 1000},
    }


@app.post("/api/chat")
async def chat(body: ChatRequest, request: Request) -> EventSourceResponse:
    message = body.message.strip()
    if not message:
        raise HTTPException(422, "message must not be blank.")
    if body.mode not in {"qa", "search"}:
        raise HTTPException(422, "mode must be qa or search.")
    repository = _repository(request)
    conversation_id = body.conversation_id
    if conversation_id is None:
        conversation_id = repository.create_conversation(body.mode)["id"]
    elif repository.get_conversation(conversation_id) is None:
        raise HTTPException(404, "Conversation not found.")
    if not repository.update_mode(conversation_id, body.mode):
        raise HTTPException(404, "Conversation not found.")
    user_message_id = repository.add_message(conversation_id, "user", message)
    assistant_message_id = str(uuid.uuid4())
    base_url = os.environ.get("LLM_BASE_URL", "http://llm:8080/v1")
    llm_up = await _llm_available(base_url)
    use_search = body.mode == "search" or not llm_up
    response_mode = (
        "retrieval_only"
        if body.mode == "search"
        else "search_fallback"
        if not llm_up
        else "generated"
    )

    async def events():
        started = time.perf_counter()
        complete = False
        assistant_text = ""
        sources: list[dict[str, Any]] = []
        notices: list[dict[str, str]] = []
        timings: dict[str, Any] = {}
        reason: str | None = None
        rejected = False
        truncated = False
        trace: dict[str, Any] = {}
        completion_state = "failed"
        semaphore: asyncio.Semaphore = request.app.state.generation_semaphore
        acquired = False
        yield {
            "event": "meta",
            "data": json.dumps(
                {
                    "conversation_id": conversation_id,
                    "user_message_id": user_message_id,
                    "assistant_message_id": assistant_message_id,
                }
            ),
        }
        try:
            if not use_search and semaphore.locked():
                yield {"event": "status", "data": json.dumps({"step": "queued", "state": "start"})}
            if not use_search:
                await semaphore.acquire()
                acquired = True
            retriever, _, tau = _load_runtime(request)
            loop = asyncio.get_running_loop()
            progress_events: asyncio.Queue[tuple[str, str, float | None]] = asyncio.Queue()

            def publish_progress(step: str, state: str, elapsed_ms: float | None) -> None:
                loop.call_soon_threadsafe(progress_events.put_nowait, (step, state, elapsed_ms))

            search_task = asyncio.create_task(
                asyncio.to_thread(
                    retriever.search_with_timings,
                    message,
                    top_k=5,
                    chunk_candidates=100,
                    progress_callback=publish_progress,
                )
            )
            while not search_task.done():
                try:
                    step, state, elapsed_ms = await asyncio.wait_for(
                        progress_events.get(), timeout=0.1
                    )
                except TimeoutError:
                    continue
                status_data: dict[str, Any] = {"step": step, "state": state}
                if elapsed_ms is not None:
                    status_data["ms"] = elapsed_ms
                yield {"event": "status", "data": json.dumps(status_data)}
            hits, timings = await search_task
            await asyncio.sleep(0)
            while True:
                try:
                    step, state, elapsed_ms = progress_events.get_nowait()
                except asyncio.QueueEmpty:
                    break
                status_data = {"step": step, "state": state}
                if elapsed_ms is not None:
                    status_data["ms"] = elapsed_ms
                yield {"event": "status", "data": json.dumps(status_data)}
            sources = [_source_payload(hit, rank) for rank, hit in enumerate(hits, 1)]
            yield {"event": "sources", "data": json.dumps({"items": sources}, ensure_ascii=False)}
            if not llm_up and body.mode != "search":
                notice = {
                    "code": "llm_unavailable",
                    "message": "Mô hình ngôn ngữ chưa sẵn sàng; đang dùng tìm kiếm.",
                }
                notices.append(notice)
                yield {
                    "event": "notice",
                    "data": json.dumps(notice, ensure_ascii=False),
                }
            if use_search:
                assistant_text = (
                    "Đã tìm thấy các điều luật liên quan."
                    if sources
                    else "Không tìm thấy nguồn phù hợp."
                )
                final = {
                    "answer": assistant_text,
                    "citations": [],
                    "rejected": False,
                    "reason": "search_mode",
                    "truncated": False,
                    "timings": timings,
                }
            else:
                yield {
                    "event": "status",
                    "data": json.dumps({"step": "generate", "state": "start"}),
                }
                client = LLMClient(
                    base_url,
                    llama_server_model_name(base_url),
                    cache_dir=Path(request.app.state.settings["cache"]["directory"]) / "llm",
                    cache_enabled=bool(request.app.state.settings["cache"]["enabled"]),
                    read_timeout=GENERATION_TIMEOUT_SECONDS,
                    max_retries=0,
                )
                final_event: dict[str, Any] | None = None
                generation_started = time.perf_counter()
                try:
                    async with asyncio.timeout(GENERATION_TIMEOUT_SECONDS):
                        async for item in answer(
                            message,
                            hits,
                            client,
                            threshold=tau,
                            token_budget=2048,
                            chars_per_token=float(
                                request.app.state.settings["generation"]["chars_per_token"]
                            ),
                            max_output_tokens=512,
                        ):
                            if item["kind"] == "token":
                                assistant_text += item["text"]
                                yield {
                                    "event": "token",
                                    "data": json.dumps({"text": item["text"]}, ensure_ascii=False),
                                }
                            elif item["kind"] == "final":
                                final_event = dict(item)
                finally:
                    await client.aclose()
                if final_event is None:
                    raise RuntimeError("Answer pipeline ended without a final event.")
                rejected = bool(final_event["rejected"])
                if rejected:
                    assistant_text = str(final_event["text"])
                citations = list(final_event.get("citations", []))
                timings["generate_ms"] = (time.perf_counter() - generation_started) * 1000
                yield {
                    "event": "status",
                    "data": json.dumps(
                        {"step": "generate", "state": "done", "ms": timings["generate_ms"]}
                    ),
                }
                final = {
                    "answer": assistant_text,
                    "citations": citations,
                    "rejected": rejected,
                    "reason": final_event.get("reason"),
                    "truncated": False,
                    "timings": timings,
                }
            final["response_mode"] = response_mode
            reason = final.get("reason")
            timings["total_ms"] = (time.perf_counter() - started) * 1000
            completion_state = "completed"
            trace = {
                "timings": timings,
                "response_mode": response_mode,
                "reason": reason,
                "notices": notices,
                "completion_state": completion_state,
            }
            repository.add_message(
                conversation_id,
                "assistant",
                assistant_text,
                sources=sources,
                trace=trace,
                rejected=rejected,
                message_id=assistant_message_id,
            )
            yield {"event": "final", "data": json.dumps(final, ensure_ascii=False)}
            complete = True
        except TimeoutError:
            assistant_text = assistant_text or "Mô hình trả lời quá lâu. Vui lòng thử lại."
            yield {
                "event": "error",
                "data": json.dumps(
                    {"code": "generation_timeout", "message": assistant_text}, ensure_ascii=False
                ),
            }
        except asyncio.CancelledError:
            truncated = True
            completion_state = "cancelled"
            raise
        except Exception as exc:
            logger.exception("Chat request failed")
            yield {
                "event": "error",
                "data": json.dumps(
                    {"code": "pipeline_error", "message": str(exc)}, ensure_ascii=False
                ),
            }
        finally:
            if not complete:
                trace["response_mode"] = response_mode
                trace["notices"] = notices
                trace["completion_state"] = completion_state
                if timings:
                    trace["timings"] = timings
                if reason is not None:
                    trace["reason"] = reason
                trace["elapsed_ms"] = (time.perf_counter() - started) * 1000
                repository.add_message(
                    conversation_id,
                    "assistant",
                    assistant_text,
                    sources=sources,
                    trace=trace,
                    rejected=rejected,
                    truncated=truncated,
                    message_id=assistant_message_id,
                )
            if acquired:
                semaphore.release()

    return EventSourceResponse(events(), ping=15)
