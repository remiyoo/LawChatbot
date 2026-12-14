"""Benchmark locally mounted embedding, reranker, and llama-server models."""

from __future__ import annotations

import json
import os
import platform
import statistics
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from legalrag.config import load_settings
from legalrag.data.download import verify_local_dataset
from legalrag.generation.model_info import gguf_file_info, llama_server_model_name

ROOT = Path(__file__).resolve().parents[1]
ARTICLES = ROOT / "data" / "processed" / "articles.jsonl"
RESULT = ROOT / "results" / "hardware_benchmark.json"
REPORT = ROOT / "docs" / "hardware_report.md"
EMBEDDING_PATH = ROOT / "models" / "embed" / "multilingual-e5-small"
RERANKER_PATH = ROOT / "models" / "rerank" / "bge-reranker-v2-m3"


def _load_article_texts(limit: int) -> list[str]:
    texts: list[str] = []
    source = ARTICLES
    if not source.is_file():
        source = verify_local_dataset(ROOT / "data") / "corpus.jsonl"
    try:
        with source.open(encoding="utf-8") as file:
            for line in file:
                record = json.loads(line)
                text = record.get("text")
                if isinstance(text, str) and text.strip():
                    texts.append(text)
                    if len(texts) == limit:
                        break
    except OSError as exc:
        raise RuntimeError(
            f"Benchmark input is unavailable: expected local article data at {source}."
        ) from exc
    if len(texts) < limit:
        raise RuntimeError(f"Benchmark needs {limit} article texts; found {len(texts)}.")
    return texts


def _host_facts() -> dict[str, Any]:
    memory_bytes = None
    processor = platform.processor()
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text(encoding="utf-8").splitlines():
            if line.lower().startswith("model name"):
                processor = line.split(":", 1)[-1].strip()
                break
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        for line in meminfo.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                memory_bytes = int(line.split()[1]) * 1024
                break
    return {
        "platform": platform.platform(),
        "processor": processor,
        "logical_cpu_count": os.cpu_count(),
        "memory_bytes_visible_to_container": memory_bytes,
        "profile": os.environ.get("PROFILE", "cpu"),
    }


def _benchmark_llm(prompt: str, model_name: str) -> dict[str, float | int]:
    base_url = os.environ.get("LLM_BASE_URL", "http://llm:8080/v1").rstrip("/")
    endpoint = f"{base_url}/chat/completions"
    payload = json.dumps(
        {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 64,
            "temperature": 0,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    first_token_at: float | None = None
    usage: dict[str, int] = {}
    with urllib.request.urlopen(request, timeout=600) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8").strip()
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            event = json.loads(line[6:])
            if event.get("choices") and first_token_at is None:
                delta = event["choices"][0].get("delta", {})
                if delta.get("content"):
                    first_token_at = time.perf_counter()
            if event.get("usage"):
                usage = event["usage"]
    finished = time.perf_counter()
    if first_token_at is None:
        raise RuntimeError("The local LLM returned no generated token during benchmarking.")
    completion_tokens = usage.get("completion_tokens", 0)
    if completion_tokens < 1:
        raise RuntimeError("The local LLM response did not include completion token usage.")
    prompt_tokens = usage.get("prompt_tokens", 0)
    if prompt_tokens < 1:
        raise RuntimeError("The local LLM response did not include prompt token usage.")
    generation_seconds = finished - first_token_at
    return {
        "prefill_seconds": first_token_at - started,
        "generation_seconds": generation_seconds,
        "generation_tokens_per_second": completion_tokens / generation_seconds,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "chars_per_token": len(prompt) / prompt_tokens,
    }


def _benchmark_prompt() -> str:
    source_text = _load_article_texts(1)[0].strip()
    if not source_text:
        raise RuntimeError("The first benchmark article is empty.")
    prompt = (source_text + " ") * (5000 // (len(source_text) + 1) + 1)
    return prompt[:5000]


def _model_metadata() -> tuple[str, dict[str, str | int]]:
    settings = load_settings()
    gguf = gguf_file_info(
        Path(settings["paths"]["models"]) / "llm",
        str(settings["generation"]["llm_gguf"]),
    )
    model_name = llama_server_model_name(os.environ.get("LLM_BASE_URL", "http://llm:8080/v1"))
    return model_name, gguf


def run_llm_only(repeats: int = 3) -> dict[str, Any]:
    """Run exactly three sequential LLM measurements and preserve other metrics."""
    if repeats != 3:
        raise ValueError("The requested LLM-only benchmark requires exactly three repeats.")
    model_name, gguf = _model_metadata()
    prompt = _benchmark_prompt()
    runs = [_benchmark_llm(prompt, model_name) for _ in range(repeats)]
    total_prefill_seconds = sum(float(run["prefill_seconds"]) for run in runs)
    total_prompt_tokens = sum(int(run["prompt_tokens"]) for run in runs)
    total_generation_seconds = sum(float(run["generation_seconds"]) for run in runs)
    total_completion_tokens = sum(int(run["completion_tokens"]) for run in runs)

    result = json.loads(RESULT.read_text(encoding="utf-8"))
    reranker = result.get("reranker")
    if not isinstance(reranker, dict) or "mean_latency_seconds" not in reranker:
        raise ValueError("Existing reranker timing is required for the single-turn estimate.")
    pair_count = int(reranker["pairs_per_run"])
    if pair_count <= 0:
        raise ValueError("Reranker benchmark pair count must be positive.")
    rerank_seconds = float(reranker["mean_latency_seconds"]) * 10 / pair_count
    prefill_rate = total_prompt_tokens / total_prefill_seconds
    generation_rate = total_completion_tokens / total_generation_seconds
    chars_per_token = statistics.fmean(float(run["chars_per_token"]) for run in runs)
    result["llm"] = {
        "model_name": model_name,
        "gguf_file": gguf,
        "benchmark_type": "llm_only",
        "measured_at": datetime.now(UTC).isoformat(),
        "repeat_count": repeats,
        "runs": runs,
        "prefill_seconds": statistics.fmean(float(run["prefill_seconds"]) for run in runs),
        "prefill_tokens_per_second": prefill_rate,
        "generation_tokens_per_second": generation_rate,
        "prompt_tokens": statistics.fmean(float(run["prompt_tokens"]) for run in runs),
        "completion_tokens": statistics.fmean(float(run["completion_tokens"]) for run in runs),
        "chars_per_token": chars_per_token,
        "estimated_turn_seconds": 1500 / prefill_rate + 150 / generation_rate + rerank_seconds,
        "estimate_components": {
            "prompt_tokens": 1500,
            "generation_tokens": 150,
            "rerank_candidates": 10,
            "rerank_seconds": rerank_seconds,
            "rerank_source_pairs": pair_count,
            "rerank_source_mean_latency_seconds": float(reranker["mean_latency_seconds"]),
        },
    }
    decisions = result.get("decisions")
    if not isinstance(decisions, dict):
        raise TypeError("Hardware benchmark decisions must be a mapping.")
    decisions["development_model"] = str(gguf["name"])
    decisions["demo_model"] = str(gguf["name"])
    decisions["chars_per_token"] = chars_per_token
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _update_chars_per_token(chars_per_token)
    _write_report(result)
    return result


def _write_report(result: dict[str, Any]) -> None:
    llm = result["llm"]
    gguf = llm.get("gguf_file", {})
    estimate_components = llm.get("estimate_components", {})
    lines = [
        "# Hardware and speed report",
        "",
        "Values below are generated from `results/hardware_benchmark.json`.",
        "",
        "## Runtime",
        "",
        f"- Platform: {result['host']['platform']}",
        f"- Processor: {result['host']['processor']}",
        f"- Logical CPUs: {result['host']['logical_cpu_count']}",
        f"- Memory visible to container (bytes): {result['host']['memory_bytes_visible_to_container']}",
        f"- Profile: {result['host']['profile']}",
        "",
        "## Measurements",
        "",
        f"- Embedding chunks per second: {result['embedding']['chunks_per_second']}",
        f"- Reranker mean latency (seconds): {result['reranker']['mean_latency_seconds']}",
        f"- LLM model ID: {llm.get('model_name', 'not recorded')}",
        f"- LLM GGUF: {gguf.get('name', 'not recorded')} ({gguf.get('size_bytes', 'unknown')} bytes)",
        f"- LLM prefill to first token (seconds): {llm['prefill_seconds']}",
        f"- LLM prefill throughput (tokens/second): {llm.get('prefill_tokens_per_second', 'not recorded')}",
        f"- LLM generation throughput (tokens/second): {llm['generation_tokens_per_second']}",
        f"- Measured characters per prompt token: {llm['chars_per_token']}",
        (
            "- Estimated single-turn time (seconds): "
            f"{llm.get('estimated_turn_seconds', 'not recorded')} "
            "(1500 prompt tokens + 150 generated tokens + 10-candidate rerank)"
        ),
        (
            "- Estimate source: three sequential LLM-only runs; rerank time scaled from "
            f"{estimate_components.get('rerank_source_pairs', 'unknown')} pairs in "
            "results/hardware_benchmark.json."
        ),
        "",
        "## Decisions",
        "",
        f"- Development model: {result['decisions']['development_model']}",
        f"- Demo model: {result['decisions']['demo_model']}",
        f"- Reranker top-N: {result['decisions']['rerank_top_n']}",
        f"- Character-to-token setting: {result['decisions']['chars_per_token']}",
    ]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _update_chars_per_token(value: float) -> None:
    import yaml

    config_path = ROOT / "configs" / "default.yaml"
    with config_path.open(encoding="utf-8") as file:
        config = yaml.safe_load(file)
    if not isinstance(config, dict) or not isinstance(config.get("generation"), dict):
        raise TypeError(f"Expected a generation mapping in {config_path}.")
    config["generation"]["chars_per_token"] = value
    with config_path.open("w", encoding="utf-8", newline="\n") as file:
        yaml.safe_dump(config, file, allow_unicode=True, sort_keys=False)


def run() -> dict[str, Any]:
    texts = _load_article_texts(500)
    from sentence_transformers import CrossEncoder, SentenceTransformer

    embedder = SentenceTransformer(str(EMBEDDING_PATH), device="cpu")
    started = time.perf_counter()
    embedder.encode(
        [f"passage: {text}" for text in texts],
        batch_size=32,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    embedding_seconds = time.perf_counter() - started

    reranker = CrossEncoder(str(RERANKER_PATH), max_length=384, device="cpu")
    pairs = [[texts[index], texts[index + 1]] for index in range(20)]
    rerank_durations: list[float] = []
    for _ in range(10):
        started = time.perf_counter()
        reranker.predict(pairs, show_progress_bar=False)
        rerank_durations.append(time.perf_counter() - started)

    settings = load_settings()
    gguf = gguf_file_info(
        Path(settings["paths"]["models"]) / "llm",
        str(settings["generation"]["llm_gguf"]),
    )
    model_name = llama_server_model_name(os.environ.get("LLM_BASE_URL", "http://llm:8080/v1"))
    llm_result = _benchmark_llm(_benchmark_prompt(), model_name)
    llm_result["model_name"] = model_name
    llm_result["gguf_file"] = gguf
    result: dict[str, Any] = {
        "host": _host_facts(),
        "embedding": {
            "chunks": len(texts),
            "elapsed_seconds": embedding_seconds,
            "chunks_per_second": len(texts) / embedding_seconds,
        },
        "reranker": {
            "pairs_per_run": len(pairs),
            "runs": len(rerank_durations),
            "mean_latency_seconds": statistics.mean(rerank_durations),
        },
        "llm": llm_result,
        "decisions": {
            "development_model": str(gguf["name"]),
            "demo_model": str(gguf["name"]),
            "rerank_top_n": 10,
            "chars_per_token": llm_result["chars_per_token"],
        },
    }
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _update_chars_per_token(llm_result["chars_per_token"])
    _write_report(json.loads(RESULT.read_text(encoding="utf-8")))
    return result


def main(llm_only: bool = False) -> None:
    result = run_llm_only() if llm_only else run()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
