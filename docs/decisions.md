# Decisions and verification log

## 2026-12-10

### Verified

- Host commands run from native Windows PowerShell with Anaconda `vsc_py_env`; application services run in Docker Desktop Linux containers. The container kernel reports WSL2, which is Docker Desktop's backend and not a WSL user distribution.
- `docker compose config --quiet` and `docker compose build` succeeded. `docker compose run --rm tools --help` lists the expected CLI commands. The full CPU-profile stack is running; API health returned `{"status":"ok"}` and the web endpoint returned the local page.
- `python tasks.py lint` and `python tasks.py test` pass. Tests cover configuration precedence, cache behavior, and flat local dataset discovery. `requirements/lock.txt` was generated from the tools container's `pip freeze`; the local editable `legalrag` install was excluded.
- The staged GGUF files are `qwen2.5-1.5b-instruct-q4_k_m.gguf` and `qwen2.5-3b-instruct-q4_k_m.gguf`. Hugging Face model metadata verified the repositories and filenames: [Qwen 1.5B GGUF](https://huggingface.co/api/models/Qwen/Qwen2.5-1.5B-Instruct-GGUF), [Qwen 3B GGUF](https://huggingface.co/api/models/Qwen/Qwen2.5-3B-Instruct-GGUF), [multilingual E5](https://huggingface.co/api/models/intfloat/multilingual-e5-small), and [BGE reranker](https://huggingface.co/api/models/BAAI/bge-reranker-v2-m3). No model weights were downloaded.
- `ghcr.io/ggml-org/llama.cpp:server` is the available CPU server image. Local image inspection and `--help` confirmed the model, thread, context, parallelism, GPU-layer, alias, host, and port flags used by Compose.
- `python tasks.py models` loaded the mounted embedding and reranker models with `HF_HUB_OFFLINE=1`; the local LLM health endpoint also responded. Measured speed and model choices are generated in [hardware_report.md](./hardware_report.md) from [hardware_benchmark.json](../results/hardware_benchmark.json).
- The staged dataset is under `data/zalo-ai-legal-text-retrieval-vn/` with root-level `corpus.jsonl` and `queries.jsonl`, plus `qrels/train.jsonl` and `qrels/test.jsonl`. The local README confirms the MTEB dataset-card license metadata is MIT and identifies GreenNode and the Zalo AI Challenge as sources. Normalized counts and validation are recorded in [data_card.md](./data_card.md) and [data_summary.json](../results/data_summary.json).
- Package names were checked against PyPI metadata and the container successfully installed the requirements. The CLI options and commands were checked with the actual container `--help` output.

### Unresolved usage constraint

- The staged MTEB README does not include terms for the original Zalo AI Challenge data. The MIT metadata is recorded as provided by that dataset card; it is not treated as proof of separate upstream challenge permissions. Verify those terms before redistribution.
- The generated hardware platform string describes the Linux container runtime. The host workflow remains native Windows PowerShell; no user WSL distribution was used.

### T04: measured small-corpus size

- Verified on 2026-12-12 from `results/splits.json`.
- Minimum required corpus: 256 laws, 10947 articles.
- Selected small corpus: 320 laws, 11951 articles, including 64 noise laws.
- Held-out selection: 10 laws by `law_key` (configured 10); 54 questions moved to OOS, 4 mixed-label questions dropped.
- Alias law keys excluded from tiny/small: 0; aliases are not counted as held-out laws.

### T06: Parquet metadata dependency

- The tools image did not include a Parquet engine. The project owner approved adding PyArrow and fetching it during the Docker image build to produce `chunk_meta.parquet`; runtime retrieval remains offline.

## 2026-12-13

### T09: live LLM model verification

- `curl.exe http://127.0.0.1:8080/v1/models` reported `qwen2.5-3b-instruct` during the T09 CLI acceptance checks. The T08 model note was corrected on 2026-12-14 after owner confirmation.

## 2026-12-14

### T08/T09 GGUF and benchmark identity

- The project owner confirmed the model actually used at T08 and T09 was Qwen2.5-3B-Instruct. The mounted file is `models/llm/qwen2.5-3b-instruct-q4_k_m.gguf`, verified at 2,104,932,768 bytes.
- The previous `results/hardware_benchmark.json` did not contain GGUF identity, so its LLM-only component was rerun three times with the 3B model. The resulting file identity, timings, and estimate are recorded in that JSON and `docs/hardware_report.md`.
- Removed the manually set llama-server alias. Verification via `/v1/models` returned `/models/qwen2.5-3b-instruct-q4_k_m.gguf`, confirming the server-generated ID follows the configured GGUF path.
