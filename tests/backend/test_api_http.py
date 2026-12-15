import asyncio
import socket

import httpx
import pytest
import uvicorn

import legalrag.api.main as api
from legalrag.api.db import Database
from legalrag.api.repository import Repository
from legalrag.config import Settings


class FakeRetriever:
    def search_with_timings(self, query, *, top_k, chunk_candidates, progress_callback=None):
        return [], {"retrieve_ms": 1.0, "rerank_ms": 0.0}


class FakeClient:
    def __init__(self, *args, **kwargs):
        self.closed = False

    async def aclose(self):
        self.closed = True


async def _llm_up(_: str) -> bool:
    return True


def _prepare_api(tmp_path, monkeypatch, answer_function, *, concurrency=1):
    repository = Repository(Database(tmp_path / "api-http.db"))
    api.app.state.repository = repository
    api.app.state.settings = Settings(
        profile="cpu",
        values={
            "cache": {"directory": str(tmp_path / ".cache"), "enabled": False},
            "generation": {"chars_per_token": 3.35},
        },
    )
    api.app.state.generation_semaphore = asyncio.Semaphore(concurrency)
    monkeypatch.setattr(api, "_llm_available", _llm_up)
    monkeypatch.setattr(api, "_load_runtime", lambda _: (FakeRetriever(), {}, 0.58))
    monkeypatch.setattr(api, "LLMClient", FakeClient)
    monkeypatch.setattr(api, "llama_server_model_name", lambda _: "fake-local-model")
    monkeypatch.setattr(api, "answer", answer_function)
    return repository


def _event_names(response_text: str) -> list[str]:
    return [
        line.removeprefix("event: ").strip()
        for line in response_text.splitlines()
        if line.startswith("event: ")
    ]


def _success_answer(text: str = "Đã trả lời"):
    async def answer_function(*args, **kwargs):
        yield {"kind": "token", "text": text}
        yield {
            "kind": "final",
            "text": text,
            "citations": [],
            "rejected": False,
            "reason": None,
        }

    return answer_function


@pytest.mark.asyncio
async def test_http_stream_success_and_two_generations_queue(tmp_path, monkeypatch):
    first_started = asyncio.Event()
    release_first = asyncio.Event()
    call_count = 0

    async def answer_function(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            first_started.set()
            await release_first.wait()
        text = f"answer-{call_count}"
        yield {"kind": "token", "text": text}
        yield {
            "kind": "final",
            "text": text,
            "citations": [],
            "rejected": False,
            "reason": None,
        }

    repository = _prepare_api(tmp_path, monkeypatch, answer_function)
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        first_task = asyncio.create_task(
            client.post("/api/chat", json={"message": "Câu hỏi thứ nhất"})
        )
        await asyncio.wait_for(first_started.wait(), timeout=2)
        second_task = asyncio.create_task(
            client.post("/api/chat", json={"message": "Câu hỏi thứ hai"})
        )
        await asyncio.sleep(0.05)
        release_first.set()
        first, second = await asyncio.wait_for(asyncio.gather(first_task, second_task), timeout=5)

    assert first.status_code == second.status_code == 200
    assert _event_names(first.text)[-1] == "final"
    assert "event: status" in second.text
    assert '"step": "queued"' in second.text
    assert _event_names(second.text)[-1] == "final"
    assert call_count == 2
    assert not api.app.state.generation_semaphore.locked()
    assert len(repository.list_conversations()) == 2


@pytest.mark.asyncio
async def test_http_timeout_releases_semaphore_and_next_request_succeeds(tmp_path, monkeypatch):
    async def timeout_answer(*args, **kwargs):
        yield {"kind": "token", "text": "Một phần"}
        await asyncio.Event().wait()

    repository = _prepare_api(tmp_path, monkeypatch, timeout_answer)
    monkeypatch.setattr(api, "GENERATION_TIMEOUT_SECONDS", 0.02)
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        timed_out = await client.post("/api/chat", json={"message": "Câu hỏi chậm"})
        assert timed_out.status_code == 200
        assert "generation_timeout" in timed_out.text
        assert not api.app.state.generation_semaphore.locked()
        saved = repository.get_conversation(repository.list_conversations()[0]["id"])
        assert saved["messages"][-1]["content"] == "Một phần"

        monkeypatch.setattr(api, "answer", _success_answer())
        succeeded = await client.post("/api/chat", json={"message": "Câu hỏi tiếp theo"})

    assert _event_names(succeeded.text)[-1] == "final"
    assert not api.app.state.generation_semaphore.locked()


@pytest.mark.asyncio
async def test_http_exception_releases_semaphore_and_next_request_succeeds(tmp_path, monkeypatch):
    async def exception_answer(*args, **kwargs):
        yield {"kind": "token", "text": "Trước lỗi"}
        raise RuntimeError("simulated generator failure")

    repository = _prepare_api(tmp_path, monkeypatch, exception_answer)
    transport = httpx.ASGITransport(app=api.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        failed = await client.post("/api/chat", json={"message": "Câu hỏi lỗi"})
        assert failed.status_code == 200
        assert "pipeline_error" in failed.text
        assert not api.app.state.generation_semaphore.locked()
        saved = repository.get_conversation(repository.list_conversations()[0]["id"])
        assert saved["messages"][-1]["content"] == "Trước lỗi"

        monkeypatch.setattr(api, "answer", _success_answer("Sau lỗi"))
        succeeded = await client.post("/api/chat", json={"message": "Câu hỏi tiếp theo"})

    assert _event_names(succeeded.text)[-1] == "final"
    assert not api.app.state.generation_semaphore.locked()


@pytest.mark.asyncio
async def test_http_client_disconnect_persists_truncated_and_next_request_works(
    tmp_path, monkeypatch
):
    cancelled = asyncio.Event()

    async def disconnect_answer(*args, **kwargs):
        yield {"kind": "token", "text": "Đã sinh một phần"}
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    repository = _prepare_api(tmp_path, monkeypatch, disconnect_answer)
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind(("127.0.0.1", 0))
    server_socket.listen()
    server_socket.setblocking(False)
    port = server_socket.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(api.app, host="127.0.0.1", port=port, log_level="critical", lifespan="off")
    )
    server_task = asyncio.create_task(server.serve(sockets=[server_socket]))

    try:
        for _ in range(100):
            if server.started:
                break
            await asyncio.sleep(0.05)
        assert server.started

        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
            async with client.stream(
                "POST", "/api/chat", json={"message": "Câu hỏi bị ngắt"}
            ) as response:
                assert response.status_code == 200
                stream_text = ""
                async for text in response.aiter_text():
                    stream_text += text
                    if "event: token" in stream_text:
                        break
            assert "Đã sinh một phần" in stream_text

            await asyncio.wait_for(cancelled.wait(), timeout=3)
            saved = None
            for _ in range(60):
                conversations = repository.list_conversations()
                if conversations:
                    saved = repository.get_conversation(conversations[0]["id"])
                    if len(saved["messages"]) == 2:
                        break
                await asyncio.sleep(0.05)
            assert saved is not None
            assert saved["messages"][-1]["truncated"] == 1
            assert saved["messages"][-1]["content"] == "Đã sinh một phần"
            assert not api.app.state.generation_semaphore.locked()

            monkeypatch.setattr(api, "answer", _success_answer("Sau khi hủy"))
            succeeded = await client.post("/api/chat", json={"message": "Câu hỏi kế tiếp"})
            assert succeeded.status_code == 200
            assert _event_names(succeeded.text)[-1] == "final"
            assert not api.app.state.generation_semaphore.locked()
    finally:
        server.should_exit = True
        await asyncio.wait_for(server_task, timeout=5)
