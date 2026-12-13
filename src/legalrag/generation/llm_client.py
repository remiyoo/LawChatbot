"""Client for a local OpenAI-compatible chat-completions server."""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
from collections.abc import AsyncIterator, Sequence
from pathlib import Path
from typing import Any, ClassVar, TypedDict

import httpx

from legalrag.generation.cache import cached, configure_cache


class ChatMessage(TypedDict):
    role: str
    content: str


class LLMClient:
    """Make synchronous chat and asynchronous streaming requests to one OpenAI API."""

    _RETRYABLE_STATUS_CODES: ClassVar[set[int]] = {502, 503, 504}

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        api_key: str = "none",
        connect_timeout: float = 5.0,
        read_timeout: float = 120.0,
        max_retries: int = 2,
        retry_delay_seconds: float = 0.25,
        cache_dir: str | Path = ".cache/llm",
        cache_enabled: bool = True,
    ) -> None:
        if not base_url.strip() or not model.strip():
            raise ValueError("LLM base_url and model must not be empty.")
        if connect_timeout <= 0 or read_timeout <= 0 or max_retries < 0 or retry_delay_seconds < 0:
            raise ValueError("LLM timeout, retry, and backoff settings are invalid.")
        self.base_url = base_url.strip().rstrip("/")
        self.model = model
        self.api_key = api_key
        self.max_retries = max_retries
        self.retry_delay_seconds = retry_delay_seconds
        timeout = httpx.Timeout(
            connect=connect_timeout,
            read=read_timeout,
            write=read_timeout,
            pool=connect_timeout,
        )
        headers = {"Authorization": f"Bearer {api_key}"}
        self._timeout = timeout
        self._headers = headers
        self._client = httpx.Client(timeout=timeout, headers=headers)
        self._async_client: httpx.AsyncClient | None = None
        configure_cache(cache_dir, enabled=cache_enabled)

        key_fingerprint = hashlib.sha256(api_key.encode("utf-8")).hexdigest()

        @cached(f"openai-compatible:{self.base_url}:{self.model}:{key_fingerprint}")
        def cached_chat(
            messages: list[ChatMessage],
            temperature: float,
            max_tokens: int,
            json_mode: bool,
        ) -> str:
            return self._chat_uncached(messages, temperature, max_tokens, json_mode)

        self._cached_chat = cached_chat

    def chat(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> str:
        """Return the assistant message content, caching non-streaming requests."""
        self._validate_request(messages, max_tokens)
        return self._cached_chat(list(messages), temperature, max_tokens, json_mode)

    def _chat_uncached(
        self,
        messages: list[ChatMessage],
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> str:
        payload = self._payload(messages, temperature, max_tokens, json_mode, stream=False)
        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.post(
                    f"{self.base_url}/chat/completions",
                    json=payload,
                )
            except httpx.TransportError:
                if attempt >= self.max_retries:
                    raise
                self._sleep_before_retry(attempt)
                continue
            if response.status_code in self._RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                response.close()
                self._sleep_before_retry(attempt)
                continue
            response.raise_for_status()
            body = response.json()
            try:
                content = body["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as exc:
                raise ValueError("LLM response has no assistant message content.") from exc
            if not isinstance(content, str):
                raise TypeError("LLM assistant message content must be a string.")
            return content
        raise RuntimeError("LLM request exhausted retries without a response.")

    async def achat_stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        json_mode: bool = False,
    ) -> AsyncIterator[str]:
        """Yield assistant text deltas from an OpenAI-compatible SSE response."""
        self._validate_request(messages, max_tokens)
        payload = self._payload(list(messages), temperature, max_tokens, json_mode, stream=True)
        async_client = self._async_client
        if async_client is None:
            async_client = httpx.AsyncClient(
                timeout=self._timeout,
                headers=self._headers,
            )
            self._async_client = async_client
        for attempt in range(self.max_retries + 1):
            yielded_content = False
            try:
                async with async_client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    json=payload,
                ) as response:
                    if (
                        response.status_code in self._RETRYABLE_STATUS_CODES
                        and attempt < self.max_retries
                    ):
                        await response.aclose()
                        await self._async_sleep_before_retry(attempt)
                        continue
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            return
                        event = json.loads(data)
                        choices = event.get("choices", [])
                        if not choices:
                            continue
                        delta = choices[0].get("delta", {})
                        content = delta.get("content")
                        if content is not None:
                            if not isinstance(content, str):
                                raise TypeError("LLM stream content must be a string.")
                            yielded_content = True
                            yield content
                    return
            except httpx.TransportError:
                if yielded_content or attempt >= self.max_retries:
                    raise
                await self._async_sleep_before_retry(attempt)
        raise RuntimeError("LLM stream exhausted retries without a response.")

    def health(self) -> dict[str, Any]:
        """Check the server's OpenAI-compatible health endpoint."""
        health_base = self.base_url.removesuffix("/v1")
        response = self._client.get(f"{health_base}/health")
        response.raise_for_status()
        body = response.json()
        if not isinstance(body, dict):
            raise TypeError("LLM health response must be a JSON object.")
        return body

    def close(self) -> None:
        """Close the synchronous HTTP connection pool."""
        self._client.close()

    async def aclose(self) -> None:
        """Close both synchronous and asynchronous HTTP connection pools."""
        self._client.close()
        if self._async_client is not None:
            await self._async_client.aclose()
            self._async_client = None

    @staticmethod
    def _validate_request(messages: Sequence[ChatMessage], max_tokens: int) -> None:
        if not messages:
            raise ValueError("LLM requests require at least one message.")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive.")
        for message in messages:
            if not isinstance(message.get("role"), str) or not isinstance(
                message.get("content"), str
            ):
                raise TypeError("Each message must contain string role and content fields.")

    def _payload(
        self,
        messages: list[ChatMessage],
        temperature: float,
        max_tokens: int,
        json_mode: bool,
        *,
        stream: bool,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        return payload

    def _sleep_before_retry(self, attempt: int) -> None:
        time.sleep(self.retry_delay_seconds * (2**attempt))

    async def _async_sleep_before_retry(self, attempt: int) -> None:
        await asyncio.sleep(self.retry_delay_seconds * (2**attempt))
