"""Prompt construction with a measured character-based token budget."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from legalrag.generation.llm_client import ChatMessage

DEFAULT_PROMPT_PATH = Path(__file__).resolve().parents[3] / "prompts" / "answer_vi.txt"


@dataclass(frozen=True)
class BuiltPrompt:
    messages: list[ChatMessage]
    sources: list[dict[str, Any]]
    estimated_tokens: int


def estimate_prompt_tokens(messages: list[ChatMessage], chars_per_token: float) -> int:
    if not math.isfinite(chars_per_token) or chars_per_token <= 0:
        raise ValueError("chars_per_token must be a positive finite number.")
    characters = sum(len(message["content"]) for message in messages)
    return math.ceil(characters / chars_per_token) + 4 * len(messages)


def _format_source(index: int, source: dict[str, Any]) -> str:
    required = ("law_id", "title", "text")
    missing = [key for key in required if not isinstance(source.get(key), str)]
    if missing:
        raise ValueError(f"Answer source is missing string fields: {', '.join(missing)}")
    return f"[{index}] {source['title']} ({source['law_id']}):\n{source['text']}"


def _user_content(
    question: str,
    sources: list[dict[str, Any]],
    summary: str | None,
    recent_turns: list[str],
) -> str:
    sections = [f"Câu hỏi:\n{question}"]
    if sources:
        sections.append(
            "Nguồn:\n"
            + "\n\n".join(
                _format_source(index, source) for index, source in enumerate(sources, start=1)
            )
        )
    if summary:
        sections.append(f"Tóm tắt:\n{summary}")
    if recent_turns:
        sections.append("Trao đổi gần đây:\n" + "\n".join(recent_turns))
    return "\n\n".join(sections)


def fit_to_budget(
    system_prompt: str,
    question: str,
    sources: list[dict[str, Any]],
    *,
    token_budget: int,
    chars_per_token: float,
    summary: str | None = None,
    recent_turns: list[str] | None = None,
) -> BuiltPrompt:
    """Keep the system, question, and highest-ranked sources within the token budget."""
    if token_budget <= 0:
        raise ValueError("token_budget must be positive.")
    if not question.strip() or not system_prompt.strip():
        raise ValueError("System prompt and question must not be empty.")
    turns = list(recent_turns or [])

    def build(
        selected_sources: list[dict[str, Any]],
        selected_summary: str | None,
        selected_turns: list[str],
    ) -> list[ChatMessage]:
        return [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": _user_content(
                    question,
                    selected_sources,
                    selected_summary,
                    selected_turns,
                ),
            },
        ]

    selected_sources: list[dict[str, Any]] = []
    messages = build(selected_sources, None, [])
    if estimate_prompt_tokens(messages, chars_per_token) > token_budget:
        raise ValueError("System prompt and question exceed the token budget.")

    for source in sources:
        candidate = [*selected_sources, dict(source)]
        if estimate_prompt_tokens(build(candidate, None, []), chars_per_token) <= token_budget:
            selected_sources.append(dict(source))
            continue

        text = source.get("text")
        if not isinstance(text, str):
            raise TypeError("Answer source is missing string field: text")
        lower = 0
        upper = len(text)
        best: dict[str, Any] | None = None
        while lower <= upper:
            middle = (lower + upper) // 2
            shortened = dict(source)
            shortened["text"] = text[:middle].rstrip() + ("…" if middle < len(text) else "")
            candidate = [*selected_sources, shortened]
            if estimate_prompt_tokens(build(candidate, None, []), chars_per_token) <= token_budget:
                best = shortened
                lower = middle + 1
            else:
                upper = middle - 1
        if best is not None:
            selected_sources.append(best)
        break

    selected_summary = summary
    messages = build(selected_sources, selected_summary, [])
    if estimate_prompt_tokens(messages, chars_per_token) > token_budget:
        selected_summary = None
        messages = build(selected_sources, None, [])

    selected_turns: list[str] = []
    for turn in reversed(turns):
        candidate_turns = [turn, *selected_turns]
        candidate_messages = build(selected_sources, selected_summary, candidate_turns)
        if estimate_prompt_tokens(candidate_messages, chars_per_token) <= token_budget:
            selected_turns = candidate_turns
    messages = build(selected_sources, selected_summary, selected_turns)
    estimated_tokens = estimate_prompt_tokens(messages, chars_per_token)
    if estimated_tokens > token_budget:
        raise RuntimeError("Prompt construction exceeded its token budget.")
    return BuiltPrompt(messages, selected_sources, estimated_tokens)


def build_answer_prompt(
    question: str,
    sources: list[dict[str, Any]],
    *,
    token_budget: int,
    chars_per_token: float,
    prompt_path: str | Path = DEFAULT_PROMPT_PATH,
    summary: str | None = None,
    recent_turns: list[str] | None = None,
) -> BuiltPrompt:
    path = Path(prompt_path)
    try:
        system_prompt = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise FileNotFoundError(f"Vietnamese answer prompt is unavailable: {path}") from exc
    return fit_to_budget(
        system_prompt,
        question,
        sources,
        token_budget=token_budget,
        chars_per_token=chars_per_token,
        summary=summary,
        recent_turns=recent_turns,
    )
