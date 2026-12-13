"""Streaming answer generation and evidence-based refusal handling."""

from __future__ import annotations

import math
from collections.abc import AsyncIterator
from typing import Any, TypedDict

from legalrag.generation.citation import extract_citations
from legalrag.generation.prompts import build_answer_prompt

REFUSAL_CODE = "KHONG_DU_CAN_CU"


class AnswerEvent(TypedDict, total=False):
    kind: str
    text: str
    prompt_tokens: int
    sources: list[dict[str, Any]]
    citations: list[int]
    invalid_citations: list[int]
    rejected: bool
    reason: str | None
    warnings: list[str]


def _source_details(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    fields = ("law_id", "law_key", "article_id", "law_year", "title")
    return [{field: source[field] for field in fields if field in source} for source in sources]


async def answer(
    question: str,
    sources: list[dict[str, Any]],
    llm_client: Any,
    *,
    threshold: float,
    token_budget: int,
    chars_per_token: float,
    max_output_tokens: int = 256,
) -> AsyncIterator[AnswerEvent]:
    """Yield prompt, text deltas, and a final answer/citation/refusal event."""
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("Refusal threshold must be between zero and one.")
    if max_output_tokens <= 0:
        raise ValueError("max_output_tokens must be positive.")
    if not sources:
        yield {
            "kind": "final",
            "text": REFUSAL_CODE,
            "citations": [],
            "invalid_citations": [],
            "rejected": True,
            "reason": "no_sources",
            "warnings": [],
            "sources": [],
        }
        return

    top_score = float(sources[0]["score"])
    if not math.isfinite(top_score):
        raise ValueError("Top retrieval score must be finite.")
    if top_score < threshold:
        yield {
            "kind": "final",
            "text": REFUSAL_CODE,
            "citations": [],
            "invalid_citations": [],
            "rejected": True,
            "reason": "below_threshold",
            "warnings": [],
            "sources": [],
        }
        return

    built = build_answer_prompt(
        question,
        sources,
        token_budget=token_budget,
        chars_per_token=chars_per_token,
    )
    yield {
        "kind": "prompt",
        "prompt_tokens": built.estimated_tokens,
        "sources": _source_details(built.sources),
    }

    chunks: list[str] = []
    async for chunk in llm_client.achat_stream(
        built.messages,
        temperature=0,
        max_tokens=max_output_tokens,
    ):
        chunks.append(chunk)
        yield {"kind": "token", "text": chunk}

    text = "".join(chunks).strip()
    model_refused = text == REFUSAL_CODE
    if model_refused:
        citations: list[int] = []
        invalid_citations: list[int] = []
        rejected = True
        reason = "model_refusal"
        warnings: list[str] = []
    else:
        extracted = extract_citations(text, len(built.sources))
        citations = extracted.citations
        invalid_citations = extracted.invalid_citations
        rejected = False
        reason = None
        warnings = ["no_citation"] if not citations else []
    yield {
        "kind": "final",
        "text": text,
        "citations": citations,
        "invalid_citations": invalid_citations,
        "rejected": rejected,
        "reason": reason,
        "warnings": warnings,
        "sources": _source_details(built.sources),
    }
