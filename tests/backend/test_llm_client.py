import asyncio
import json
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest

from legalrag.generation.llm_client import ChatMessage, LLMClient


@pytest.fixture(scope="module")
def fake_llm_url() -> Iterator[str]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [
        sys.executable,
        "-c",
        (
            "import runpy, uvicorn; "
            "app = runpy.run_path('tests/fixtures/fake_llm.py')['app']; "
            f"uvicorn.run(app, host='127.0.0.1', port={port}, log_level='error')"
        ),
    ]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    base_url = f"http://127.0.0.1:{port}/v1"
    try:
        for _ in range(100):
            if process.poll() is not None:
                stdout, stderr = process.communicate()
                raise RuntimeError(
                    f"Fake LLM server exited before becoming ready: {stdout}{stderr}"
                )
            try:
                response = httpx.get(f"http://127.0.0.1:{port}/health", timeout=0.2)
                if response.is_success:
                    break
            except httpx.TransportError:
                time.sleep(0.05)
        else:
            raise RuntimeError("Fake LLM server did not become ready.")
        yield base_url
    finally:
        process.terminate()
        process.wait(timeout=5)


def _reset_server(base_url: str) -> None:
    httpx.post(f"{base_url.removesuffix('/v1')}/__reset", timeout=2).raise_for_status()


def _message(text: str) -> list[ChatMessage]:
    return [{"role": "user", "content": text}]


def test_health_json_mode_and_non_stream_cache(fake_llm_url: str, tmp_path: Path) -> None:
    _reset_server(fake_llm_url)
    client = LLMClient(fake_llm_url, "fake-model", cache_dir=tmp_path)
    try:
        assert client.health() == {"status": "ok"}
        assert client.chat(_message("cache this")) == "fake response: cache this"
        assert client.chat(_message("cache this")) == "fake response: cache this"
        json_response = client.chat(_message("json"), json_mode=True)
        assert json.loads(json_response) == {"echo": "json"}
        stats = httpx.get(
            f"{fake_llm_url.removesuffix('/v1')}/__stats",
            timeout=2,
        ).json()
        assert stats == {"cache this": 1, "json": 1}
    finally:
        client.close()


def test_async_stream_returns_text_deltas(fake_llm_url: str, tmp_path: Path) -> None:
    _reset_server(fake_llm_url)
    client = LLMClient(fake_llm_url, "fake-model", cache_dir=tmp_path)

    async def collect() -> str:
        return "".join([chunk async for chunk in client.achat_stream(_message("stream"))])

    try:
        assert asyncio.run(collect()) == "fake response: stream"
    finally:
        asyncio.run(client.aclose())


def test_retry_recovers_from_temporary_server_failure(fake_llm_url: str, tmp_path: Path) -> None:
    _reset_server(fake_llm_url)
    client = LLMClient(
        fake_llm_url,
        "fake-model",
        cache_dir=tmp_path,
        max_retries=1,
        retry_delay_seconds=0,
    )
    try:
        assert client.chat(_message("__retry__ once")) == "fake response: __retry__ once"
        stats = httpx.get(
            f"{fake_llm_url.removesuffix('/v1')}/__stats",
            timeout=2,
        ).json()
        assert stats["__retry__ once"] == 2
    finally:
        client.close()


def test_read_timeout_is_reported(fake_llm_url: str, tmp_path: Path) -> None:
    _reset_server(fake_llm_url)
    client = LLMClient(
        fake_llm_url,
        "fake-model",
        cache_dir=tmp_path,
        connect_timeout=1,
        read_timeout=0.03,
        max_retries=0,
    )
    try:
        with pytest.raises(httpx.TimeoutException):
            client.chat(_message("__delay__ timeout"))
    finally:
        client.close()
