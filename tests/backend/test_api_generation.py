import asyncio
import json

import pytest
from starlette.requests import Request

import legalrag.api.main as api
from legalrag.api.db import Database
from legalrag.api.repository import Repository
from legalrag.config import Settings


class FakeRetriever:
    def search_with_timings(self, query, *, top_k, chunk_candidates, progress_callback=None):
        if progress_callback is not None:
            progress_callback("retrieve", "start", None)
            progress_callback("retrieve", "done", 1.0)
        hit = {
            "law_id": "01/2021/nd-cp",
            "law_key": "01/2021/nd-cp",
            "article_id": "2",
            "law_year": 2021,
            "title": "Điều khoản",
            "text": "Nội dung điều khoản.",
            "score": 0.9,
        }
        return [hit][:top_k], {"retrieve_ms": 1.0, "rerank_ms": 0.0}


class FakeClient:
    def __init__(self, *args, **kwargs):
        pass

    async def aclose(self):
        pass


async def _llm_up() -> bool:
    return True


def _request() -> Request:
    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/chat",
        "raw_path": b"/api/chat",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"testserver")],
        "client": ("127.0.0.1", 1234),
        "server": ("testserver", 80),
        "app": api.app,
    }
    return Request(scope, receive)


def _prepare_api(tmp_path, monkeypatch, answer_function) -> None:
    api.app.state.repository = Repository(Database(tmp_path / "var" / "app.db"))
    api.app.state.settings = Settings(
        profile="cpu",
        values={
            "cache": {"directory": str(tmp_path / ".cache"), "enabled": False},
            "generation": {"chars_per_token": 3.35},
        },
    )
    api.app.state.generation_semaphore = asyncio.Semaphore(1)
    monkeypatch.setattr(api, "_llm_available", lambda _: _llm_up())
    monkeypatch.setattr(api, "_load_runtime", lambda _: (FakeRetriever(), {}, 0.58))
    monkeypatch.setattr(api, "LLMClient", FakeClient)
    monkeypatch.setattr(api, "llama_server_model_name", lambda _: "fake-local-model")
    monkeypatch.setattr(api, "answer", answer_function)


def _chunk_text(chunk) -> str:
    if isinstance(chunk, dict):
        return f"event: {chunk['event']}\ndata: {chunk['data']}\n\n"
    return chunk.decode("utf-8") if isinstance(chunk, bytes) else str(chunk)


def _event_names(payload: str) -> list[str]:
    return [
        line.removeprefix("event: ").strip()
        for line in payload.splitlines()
        if line.startswith("event: ")
    ]


def _event_data(payload: str, event_name: str) -> dict:
    for block in payload.split("\n\n"):
        lines = block.splitlines()
        if f"event: {event_name}" in lines:
            data_line = next(line for line in lines if line.startswith("data: "))
            return json.loads(data_line.removeprefix("data: "))
    raise AssertionError(f"Missing SSE event: {event_name}")


async def _collect(response) -> str:
    parts = []
    async for chunk in response.body_iterator:
        parts.append(_chunk_text(chunk))
    return "".join(parts)


def test_chat_emits_tokens_then_final_and_persists_assistant(tmp_path, monkeypatch) -> None:
    async def answer_function(*args, **kwargs):
        yield {"kind": "token", "text": "Đã trả lời [1]."}
        yield {
            "kind": "final",
            "text": "Đã trả lời [1].",
            "citations": [1],
            "rejected": False,
            "reason": None,
        }

    async def scenario():
        _prepare_api(tmp_path, monkeypatch, answer_function)
        response = await api.chat(api.ChatRequest(message="Câu hỏi"), _request())
        payload = await _collect(response)
        names = _event_names(payload)
        assert (
            names.index("meta")
            < names.index("sources")
            < names.index("token")
            < names.index("final")
        )
        meta_line = next(line[6:] for line in payload.splitlines() if line.startswith("data: {"))
        meta = json.loads(meta_line)
        conversation = api.app.state.repository.get_conversation(meta["conversation_id"])
        assert [item["role"] for item in conversation["messages"]] == ["user", "assistant"]
        assert conversation["messages"][1]["content"] == "Đã trả lời [1]."
        assert not api.app.state.generation_semaphore.locked()

    asyncio.run(scenario())


def test_second_generation_is_queued_until_first_releases_semaphore(tmp_path, monkeypatch) -> None:
    async def scenario():
        first_started = asyncio.Event()
        release_first = asyncio.Event()
        queued = asyncio.Event()
        answer_count = 0

        async def answer_function(*args, **kwargs):
            nonlocal answer_count
            answer_count += 1
            if answer_count == 1:
                first_started.set()
                await release_first.wait()
            yield {"kind": "token", "text": "x"}
            yield {
                "kind": "final",
                "text": "x",
                "citations": [],
                "rejected": False,
                "reason": None,
            }

        _prepare_api(tmp_path, monkeypatch, answer_function)
        first = await api.chat(api.ChatRequest(message="Câu hỏi một"), _request())

        async def read_stream(response, watch_queue=False):
            parts = []
            async for chunk in response.body_iterator:
                text = _chunk_text(chunk)
                parts.append(text)
                if (
                    watch_queue
                    and isinstance(chunk, dict)
                    and chunk.get("event") == "status"
                    and json.loads(chunk["data"]).get("step") == "queued"
                ):
                    queued.set()
            return "".join(parts)

        first_task = asyncio.create_task(read_stream(first))
        await asyncio.wait_for(first_started.wait(), timeout=2)
        second = await api.chat(api.ChatRequest(message="Câu hỏi hai"), _request())
        second_task = asyncio.create_task(read_stream(second, watch_queue=True))
        await asyncio.wait_for(queued.wait(), timeout=2)
        release_first.set()
        first_text, second_text = await asyncio.gather(first_task, second_task)
        assert '"step": "queued"' in second_text
        assert _event_names(first_text)[-1] == "final"
        assert _event_names(second_text)[-1] == "final"
        assert not api.app.state.generation_semaphore.locked()

    asyncio.run(scenario())


def test_generation_timeout_releases_semaphore(tmp_path, monkeypatch) -> None:
    async def answer_function(*args, **kwargs):
        yield {"kind": "token", "text": "Đang trả lời"}
        raise TimeoutError("simulated timeout")

    async def scenario():
        _prepare_api(tmp_path, monkeypatch, answer_function)
        response = await api.chat(api.ChatRequest(message="Câu hỏi"), _request())
        payload = await _collect(response)
        assert "event: error" in payload
        assert not api.app.state.generation_semaphore.locked()
        conversation = api.app.state.repository.list_conversations()[0]
        saved = api.app.state.repository.get_conversation(conversation["id"])
        assert saved["messages"][-1]["content"] == "Đang trả lời"

    asyncio.run(scenario())


def test_cancelled_generation_is_persisted_as_truncated(tmp_path, monkeypatch) -> None:
    async def answer_function(*args, **kwargs):
        yield {"kind": "token", "text": "Một phần"}
        await asyncio.Event().wait()

    async def scenario():
        _prepare_api(tmp_path, monkeypatch, answer_function)
        response = await api.chat(api.ChatRequest(message="Câu hỏi"), _request())
        token_seen = asyncio.Event()

        async def read_until_cancelled():
            async for chunk in response.body_iterator:
                if isinstance(chunk, dict) and chunk.get("event") == "token":
                    token_seen.set()

        stream_task = asyncio.create_task(read_until_cancelled())
        await asyncio.wait_for(token_seen.wait(), timeout=2)
        stream_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await stream_task

        saved = api.app.state.repository.get_conversation(
            api.app.state.repository.list_conversations()[0]["id"]
        )
        assert saved["messages"][-1]["truncated"] == 1
        assert saved["messages"][-1]["trace"]["completion_state"] == "cancelled"
        assert not api.app.state.generation_semaphore.locked()

    asyncio.run(scenario())


def test_fallback_metadata_is_persisted_and_returned_by_history(tmp_path, monkeypatch) -> None:
    async def llm_down(_: str) -> bool:
        return False

    async def scenario() -> None:
        async def answer_unused(*args, **kwargs):
            yield {"kind": "final", "text": "", "citations": [], "rejected": False, "reason": None}

        _prepare_api(tmp_path, monkeypatch, answer_unused)
        monkeypatch.setattr(api, "_llm_available", llm_down)
        response = await api.chat(api.ChatRequest(message="Câu hỏi"), _request())
        payload = await _collect(response)
        meta = _event_data(payload, "meta")
        final = _event_data(payload, "final")
        history = api.get_conversation(meta["conversation_id"], _request())
        assistant = history["messages"][-1]

        assert final["response_mode"] == "search_fallback"
        assert assistant["sources"][0]["article_id"] == "2"
        assert assistant["trace"] == {
            "timings": assistant["trace"]["timings"],
            "response_mode": "search_fallback",
            "reason": "search_mode",
            "notices": [
                {
                    "code": "llm_unavailable",
                    "message": "Mô hình ngôn ngữ chưa sẵn sàng; đang dùng tìm kiếm.",
                }
            ],
            "completion_state": "completed",
        }
        assert assistant["trace"]["timings"]["retrieve_ms"] == 1.0
        assert assistant["trace"]["timings"]["rerank_ms"] == 0.0
        assert assistant["rejected"] == 0
        assert assistant["truncated"] == 0
        assert _event_data(payload, "notice")["code"] == "llm_unavailable"

    asyncio.run(scenario())


def test_history_summaries_count_empty_and_user_only_conversations(tmp_path) -> None:
    repository = Repository(Database(tmp_path / "count.db"))
    empty = repository.create_conversation()
    user_only = repository.create_conversation()
    repository.add_message(user_only["id"], "user", "Câu hỏi chưa có câu trả lời.")

    summaries = {item["id"]: item for item in repository.list_conversations()}

    assert summaries[empty["id"]]["message_count"] == 0
    assert summaries[user_only["id"]]["message_count"] == 1
