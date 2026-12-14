"""Run one local retrieval-and-answer pipeline request from the CLI."""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

import typer
import yaml

from legalrag.config import load_settings
from legalrag.generation.answer import AnswerEvent, answer
from legalrag.generation.calibration import calibration_fingerprint, sha256_file
from legalrag.generation.llm_client import LLMClient
from legalrag.generation.model_info import llama_server_model_name
from legalrag.retrieval.index import load_index_manifest
from legalrag.retrieval.retriever import Retriever


async def _consume_answer(
    question: str,
    hits: list[dict[str, Any]],
    client: LLMClient,
    *,
    threshold: float,
    token_budget: int,
    chars_per_token: float,
) -> tuple[dict[str, Any], dict[str, float]]:
    started = time.perf_counter()
    prompt_seconds = 0.0
    generation_started: float | None = None
    final_event: AnswerEvent | None = None
    async for event in answer(
        question,
        hits,
        client,
        threshold=threshold,
        token_budget=token_budget,
        chars_per_token=chars_per_token,
    ):
        now = time.perf_counter()
        if event["kind"] == "prompt":
            prompt_seconds = now - started
            generation_started = now
        elif event["kind"] == "final":
            final_event = event
    if final_event is None:
        raise RuntimeError("Answer pipeline ended without a final event.")
    generation_seconds = (
        time.perf_counter() - generation_started if generation_started is not None else 0.0
    )
    return dict(final_event), {
        "prompt": prompt_seconds,
        "generation": generation_seconds,
    }


async def _consume_answer_and_close(
    question: str,
    hits: list[dict[str, Any]],
    client: LLMClient,
    *,
    threshold: float,
    token_budget: int,
    chars_per_token: float,
) -> tuple[dict[str, Any], dict[str, float]]:
    try:
        return await _consume_answer(
            question,
            hits,
            client,
            threshold=threshold,
            token_budget=token_budget,
            chars_per_token=chars_per_token,
        )
    finally:
        await client.aclose()


def _format_reason(outcome: dict[str, Any], threshold: float, top_score: float | None) -> str:
    reason = outcome.get("reason")
    if reason == "below_threshold":
        return (
            f"Điểm top-1 {top_score:.4f} thấp hơn ngưỡng τ={threshold:.2f}."
            if top_score is not None
            else f"Điểm top-1 thấp hơn ngưỡng τ={threshold:.2f}."
        )
    if reason == "no_sources":
        return "Không truy hồi được nguồn."
    if reason == "model_refusal":
        return "Mô hình trả về KHONG_DU_CAN_CU."
    return "Không bị từ chối."


def main(question: str) -> None:
    if not question.strip():
        raise typer.BadParameter("Câu hỏi không được để trống.")
    settings = load_settings()
    retrieval_settings = yaml.safe_load(Path("configs/retrieval.yaml").read_text(encoding="utf-8"))
    if not isinstance(retrieval_settings, dict):
        raise TypeError("Retrieval settings must be a YAML mapping.")
    dev_path = Path(settings["paths"]["data"]) / "processed" / "questions_dev.jsonl"
    oos_path = Path(settings["paths"]["data"]) / "processed" / "oos_questions.jsonl"
    _, manifest, _ = load_index_manifest(
        corpus_size="small",
        strategy="structure",
        settings=settings,
        retrieval_settings=retrieval_settings,
    )
    calibration_path = Path(settings["paths"]["index"]) / "calibration.json"
    if not calibration_path.is_file():
        raise FileNotFoundError("Calibration is missing; run `python tasks.py calibrate` first.")
    calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
    threshold = float(calibration["tau"])
    expected_config_sha256 = calibration_fingerprint(
        retrieval_settings,
        manifest,
        dev_sha256=sha256_file(dev_path),
        oos_sha256=sha256_file(oos_path),
        rerank_top_n=int(retrieval_settings["reranker"]["top_n"]),
    )
    if calibration.get("config_sha256") != expected_config_sha256:
        typer.echo(
            "CẢNH BÁO: cấu hình retrieval/index/dữ liệu khác với lúc hiệu chuẩn ngưỡng τ.",
            err=True,
        )

    rerank_top_n = int(retrieval_settings["reranker"]["top_n"])
    retriever = Retriever(
        corpus_size="small",
        strategy="structure",
        backend="hybrid",
        settings=settings,
        retrieval_settings=retrieval_settings,
        rerank=True,
        rrf_k=60,
        k_each=50,
        rerank_top_n=rerank_top_n,
    )
    client: LLMClient | None = None
    started = time.perf_counter()
    try:
        retrieval_started = time.perf_counter()
        hits = retriever.search(question, top_k=5, chunk_candidates=100)
        retrieval_seconds = time.perf_counter() - retrieval_started
        base_url = os.environ.get("LLM_BASE_URL", "http://llm:8080/v1")
        client = LLMClient(
            base_url,
            llama_server_model_name(base_url),
            cache_dir=Path(settings["cache"]["directory"]) / "llm",
            cache_enabled=bool(settings["cache"]["enabled"]),
        )
        context_length = int(os.environ.get("LLM_CTX", "3072"))
        output_budget = 256
        token_budget = context_length - output_budget - 256
        if token_budget <= 0:
            raise ValueError("LLM context length is too small for the answer prompt.")
        outcome, answer_timing = asyncio.run(
            _consume_answer_and_close(
                question,
                hits,
                client,
                threshold=threshold,
                token_budget=token_budget,
                chars_per_token=float(settings["generation"]["chars_per_token"]),
            )
        )
        client = None
        total_seconds = time.perf_counter() - started

        typer.echo("Top-5 Điều:")
        for rank, hit in enumerate(hits, start=1):
            year = hit.get("law_year")
            if year is None:
                raise ValueError(f"Retrieved article has no law year: {hit['law_id']}")
            typer.echo(
                f"{rank}. {str(hit['law_id']).upper()} — Điều {hit['article_id']} ({year}), "
                f"score={float(hit['score']):.4f}"
            )
        typer.echo("\nCâu trả lời:")
        typer.echo(str(outcome["text"]))
        typer.echo("\nTrích dẫn:")
        citations = list(outcome.get("citations", []))
        citation_sources = list(outcome.get("sources", []))
        if not citations:
            typer.echo("(không có trích dẫn hợp lệ)")
        for citation in citations:
            source = citation_sources[citation - 1]
            typer.echo(
                f"[{citation}] {str(source['law_id']).upper()} — "
                f"Điều {source['article_id']} ({source.get('law_year', 'năm chưa rõ')}), "
                f"{source['title']}"
            )
        invalid = list(outcome.get("invalid_citations", []))
        if invalid:
            typer.echo(f"Trích dẫn không hợp lệ: {invalid}")
        rejected = bool(outcome["rejected"])
        typer.echo(f"\nBị từ chối: {'có' if rejected else 'không'}")
        typer.echo(
            f"Lý do: {_format_reason(outcome, threshold, float(hits[0]['score']) if hits else None)}"
        )
        warnings = list(outcome.get("warnings", []))
        if warnings:
            typer.echo(f"Cảnh báo: {', '.join(warnings)}")
        typer.echo(
            "\nThời gian: "
            f"retrieval={retrieval_seconds:.3f}s, "
            f"prompt={answer_timing['prompt']:.3f}s, "
            f"generation={answer_timing['generation']:.3f}s, "
            f"total={total_seconds:.3f}s"
        )
    finally:
        retriever.close()
        if client is not None:
            asyncio.run(client.aclose())
