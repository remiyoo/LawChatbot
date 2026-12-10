"""Benchmark locally mounted embedding, reranker, and llama-server models."""

from __future__ import annotations

import json
import os
import platform
import statistics
import time
import urllib.request
from pathlib import Path
from typing import Any

from legalrag.data.download import verify_local_dataset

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


def _benchmark_llm(prompt: str) -> dict[str, float | int]:
    base_url = os.environ.get("LLM_BASE_URL", "http://llm:8080/v1").rstrip("/")
    endpoint = f"{base_url}/chat/completions"
    payload = json.dumps(
        {
            "model": os.environ.get("LLM_MODEL", "qwen2.5-3b-instruct"),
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
    return {
        "prefill_seconds": first_token_at - started,
        "generation_tokens_per_second": completion_tokens / (finished - first_token_at),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "chars_per_token": len(prompt) / prompt_tokens,
    }


def _write_report(result: dict[str, Any]) -> None:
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
        f"- LLM prefill to first token (seconds): {result['llm']['prefill_seconds']}",
        f"- LLM generation tokens per second: {result['llm']['generation_tokens_per_second']}",
        f"- Measured characters per prompt token: {result['llm']['chars_per_token']}",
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

    source_text = texts[0].strip()
    if not source_text:
        raise RuntimeError("The first benchmark article is empty.")
    prompt = (source_text + " ") * (5000 // (len(source_text) + 1) + 1)
    prompt = prompt[:5000]
    llm_result = _benchmark_llm(prompt)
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
            "development_model": "qwen2.5-1.5b-instruct-q4_k_m.gguf",
            "demo_model": "qwen2.5-3b-instruct-q4_k_m.gguf",
            "rerank_top_n": 10,
            "chars_per_token": llm_result["chars_per_token"],
        },
    }
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _update_chars_per_token(llm_result["chars_per_token"])
    _write_report(json.loads(RESULT.read_text(encoding="utf-8")))
    return result


def main() -> None:
    result = run()
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
