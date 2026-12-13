import asyncio
from pathlib import Path
from typing import Any

import pytest

from legalrag.generation.answer import answer
from legalrag.generation.calibration import calibrate_threshold
from legalrag.generation.citation import extract_citations
from legalrag.generation.prompts import build_answer_prompt, estimate_prompt_tokens


def _source(article_id: str, text: str, score: float = 0.9) -> dict[str, Any]:
    return {
        "law_id": "01/2020/NĐ-CP",
        "law_key": "01/2020/nd-cp",
        "article_id": article_id,
        "law_year": 2020,
        "title": f"Điều {article_id}. Quy định",
        "text": text,
        "score": score,
    }


def test_extract_citations_discards_invalid_and_deduplicates_valid() -> None:
    extracted = extract_citations("Sai [0], [9]; đúng [1], lặp [1], rồi [2].", 2)

    assert extracted.citations == [1, 2]
    assert extracted.invalid_citations == [0, 9]


def test_prompt_budget_truncates_lower_priority_sources(tmp_path: Path) -> None:
    prompt_path = tmp_path / "answer_vi.txt"
    prompt_path.write_text("Chỉ dùng nguồn.", encoding="utf-8")
    sources = [
        _source("1", "A" * 3000),
        _source("2", "nguồn thứ hai"),
    ]

    built = build_answer_prompt(
        "Câu hỏi ngắn",
        sources,
        token_budget=120,
        chars_per_token=4,
        prompt_path=prompt_path,
    )

    assert built.estimated_tokens <= 120
    assert len(built.sources) == 1
    assert len(built.sources[0]["text"]) < len(sources[0]["text"])
    assert estimate_prompt_tokens(built.messages, 4) == built.estimated_tokens


def test_prompt_budget_rejects_system_and_question_overflow(tmp_path: Path) -> None:
    prompt_path = tmp_path / "answer_vi.txt"
    prompt_path.write_text("S" * 500, encoding="utf-8")

    with pytest.raises(ValueError, match="exceed"):
        build_answer_prompt(
            "Q" * 500,
            [],
            token_budget=10,
            chars_per_token=4,
            prompt_path=prompt_path,
        )


class _FakeStreamingLLM:
    def __init__(self, chunks: list[str]) -> None:
        self.chunks = chunks
        self.calls = 0

    async def achat_stream(self, messages, *, temperature: float, max_tokens: int):
        self.calls += 1
        for chunk in self.chunks:
            yield chunk


def _collect_answer(**kwargs: Any) -> list[dict[str, Any]]:
    async def collect() -> list[dict[str, Any]]:
        return [event async for event in answer(**kwargs)]

    return asyncio.run(collect())


def test_answer_refuses_below_threshold_without_calling_llm() -> None:
    llm = _FakeStreamingLLM(["should not be called"])
    events = _collect_answer(
        question="Câu hỏi",
        sources=[_source("1", "Văn bản.", score=0.2)],
        llm_client=llm,
        threshold=0.5,
        token_budget=1200,
        chars_per_token=4,
    )

    assert events[-1]["rejected"] is True
    assert events[-1]["reason"] == "below_threshold"
    assert llm.calls == 0


def test_answer_streams_text_and_returns_validated_citation_map() -> None:
    llm = _FakeStreamingLLM(["Nội dung căn cứ", " [1]."])
    events = _collect_answer(
        question="Câu hỏi",
        sources=[_source("12", "Nội dung Điều 12.")],
        llm_client=llm,
        threshold=0.5,
        token_budget=1200,
        chars_per_token=4,
    )
    final = events[-1]

    assert [event["kind"] for event in events] == ["prompt", "token", "token", "final"]
    assert final["text"] == "Nội dung căn cứ [1]."
    assert final["citations"] == [1]
    assert final["sources"][0]["article_id"] == "12"
    assert final["rejected"] is False


def test_answer_marks_model_refusal_and_missing_citations() -> None:
    refusal = _FakeStreamingLLM(["KHONG_DU_CAN_CU"])
    refused = _collect_answer(
        question="Câu hỏi",
        sources=[_source("1", "Văn bản.")],
        llm_client=refusal,
        threshold=0.5,
        token_budget=1200,
        chars_per_token=4,
    )
    uncited = _FakeStreamingLLM(["Trả lời không dẫn nguồn."])
    uncited_events = _collect_answer(
        question="Câu hỏi",
        sources=[_source("1", "Văn bản.")],
        llm_client=uncited,
        threshold=0.5,
        token_budget=1200,
        chars_per_token=4,
    )

    assert refused[-1]["rejected"] is True
    assert refused[-1]["reason"] == "model_refusal"
    assert uncited_events[-1]["warnings"] == ["no_citation"]


def test_calibration_selects_max_f1_threshold_subject_to_recall_floor() -> None:
    result = calibrate_threshold(
        [0.95, 0.90, 0.70, 0.20],
        [True, True, False, False],
        recall_floor=0.9,
    )

    assert result["threshold"] == 0.9
    assert result["recall_answerable"] == 1.0
    assert result["f1_answerable"] == 1.0
    assert result["oos_rejection_rate"] == 1.0


def test_calibration_requires_dev_and_oos_examples() -> None:
    with pytest.raises(ValueError, match="both answerable and OOS"):
        calibrate_threshold([0.8], [True])
