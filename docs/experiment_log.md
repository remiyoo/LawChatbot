# Experiment log

## Day 1: T00-T03

- T00: Docker images built; tools CLI, Compose configuration, API health, and web response verified.
- T01: configuration/cache tests, lint, and formatting checks passed.
- T02: local embedding and reranker loaded offline; model weights were not downloaded. Measurements and selected settings are generated in [hardware_report.md](./hardware_report.md) from [hardware_benchmark.json](../results/hardware_benchmark.json).
- T03: local dataset normalized and acceptance invariants checked. Measured counts and source/license notes are generated in [data_card.md](./data_card.md) from [data_summary.json](../results/data_summary.json).

Metrics in the tables are rounded to four decimal places; full precision remains in `results/`.
- T04: deterministic `test300`/`dev`/`pool`, held-out/OOS, and tiny/small corpus artifacts generated; exact sizes and hashes are in `results/splits.json`.
- T05: deterministic `fixed` and `structure` chunks generated for `small` and `tiny`; structure reconstruction and chunk-ID uniqueness checks passed.

- T06: BM25 and dense indexes built for small and tiny; tiny smoke and E1 dev completed; index timings are generated in `hardware_report.md`; official test was not run.

## E1: BM25, dense và hybrid trên dev

Generated from `results/runs/e01_bm25_dense_hybrid/metrics.json` (200 queries; metrics rounded to four decimal places).

| Variant | corpus_size | articles | chunks | embedding | reranker | rerank_top_n | seed | run date |
| --- | --- | ---: | ---: | --- | --- | ---: | ---: | --- |
| bm25 | small | 11951 | 16070 | multilingual-e5-small | bge-reranker-v2-m3 (off) | 10 | 42 | 2026-12-13 |
| dense | small | 11951 | 16070 | multilingual-e5-small | bge-reranker-v2-m3 (off) | 10 | 42 | 2026-12-13 |
| hybrid | small | 11951 | 16070 | multilingual-e5-small | bge-reranker-v2-m3 (off) | 10 | 42 | 2026-12-13 |

| Variant | hit@1 | hit@1 count/200 | hit@5 | hit@5 count/200 | hit@10 | hit@10 count/200 | recall@1 | recall@5 | recall@10 | mrr | ndcg@10 | mean/query (s) | p95/query (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| bm25 | 0.5750 | 115 | 0.8050 | 161 | 0.8700 | 174 | 0.5725 | 0.7967 | 0.8617 | 0.6769 | 0.7207 | 0.0012 | 0.0015 |
| dense | 0.5950 | 119 | 0.8700 | 174 | 0.9100 | 182 | 0.5867 | 0.8592 | 0.8992 | 0.7095 | 0.7525 | 0.0016 | 0.0020 |
| hybrid | 0.6200 | 124 | 0.8750 | 175 | 0.9250 | 185 | 0.6175 | 0.8667 | 0.9167 | 0.7248 | 0.7694 | 0.0020 | 0.0024 |

## E2: fixed so với structure trên dev (hybrid, không rerank)

Generated from `results/runs/e02_fixed/metrics.json`, `results/runs/e02_structure/metrics.json` (200 queries; metrics rounded to four decimal places).

| Variant | corpus_size | articles | chunks | embedding | reranker | rerank_top_n | seed | run date |
| --- | --- | ---: | ---: | --- | --- | ---: | ---: | --- |
| fixed | small | 11951 | 16506 | multilingual-e5-small | bge-reranker-v2-m3 (off) | 10 | 42 | 2026-12-13 |
| structure | small | 11951 | 16070 | multilingual-e5-small | bge-reranker-v2-m3 (off) | 10 | 42 | 2026-12-13 |

| Variant | hit@1 | hit@1 count/200 | hit@5 | hit@5 count/200 | hit@10 | hit@10 count/200 | recall@1 | recall@5 | recall@10 | mrr | ndcg@10 | mean/query (s) | p95/query (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | 0.6100 | 122 | 0.8600 | 172 | 0.9200 | 184 | 0.6075 | 0.8517 | 0.9117 | 0.7125 | 0.7593 | 0.0136 | 0.0173 |
| structure | 0.6200 | 124 | 0.8750 | 175 | 0.9250 | 185 | 0.6175 | 0.8667 | 0.9167 | 0.7248 | 0.7694 | 0.0027 | 0.0033 |

## E3: rerank bật/tắt trên dev (hybrid, structure)

Generated from `results/runs/e03_rerank_off/metrics.json`, `results/runs/e03_rerank_on/metrics.json` (200 queries; metrics rounded to four decimal places).

| Variant | corpus_size | articles | chunks | embedding | reranker | rerank_top_n | seed | run date |
| --- | --- | ---: | ---: | --- | --- | ---: | ---: | --- |
| rerank_off | small | 11951 | 16070 | multilingual-e5-small | bge-reranker-v2-m3 (off) | 10 | 42 | 2026-12-13 |
| rerank_on | small | 11951 | 16070 | multilingual-e5-small | bge-reranker-v2-m3 (on) | 10 | 42 | 2026-12-13 |

| Variant | hit@1 | hit@1 count/200 | hit@5 | hit@5 count/200 | hit@10 | hit@10 count/200 | recall@1 | recall@5 | recall@10 | mrr | ndcg@10 | mean/query (s) | p95/query (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rerank_off | 0.6200 | 124 | 0.8750 | 175 | 0.9250 | 185 | 0.6175 | 0.8667 | 0.9167 | 0.7248 | 0.7694 | 0.0028 | 0.0035 |
| rerank_on | 0.8050 | 161 | 0.9050 | 181 | 0.9150 | 183 | 0.7992 | 0.8967 | 0.9067 | 0.8501 | 0.8617 | 8.4397 | 11.2707 |

### E3 diagnosis (saved predictions; no rerun)

- `rerank_top_n=10` is applied to **chunks**, before article aggregation. The resulting list averages 8.5300 distinct articles; 137/200 queries have fewer than 10, and 63 have 10.
- hit@10 changes from 185 to 183 queries: 2 previously-hit queries become misses and 0 go the other way.
- The reranker scores only the first top-N fused chunks. Multiple selected chunks can belong to one article and collapse during aggregation; candidates after the chunk cutoff are not used to refill the article list.
- Proposed follow-up, **not applied or rerun pending approval**: form at least 10 distinct article candidates before reranking (and define the article-level score), then compare against this saved baseline.

- T07: E1 (BM25/dense/hybrid), E2 (fixed/structure) và E3 (rerank bật/tắt) đã chạy trên dev; không chạy tập test.

## T08: LLM client và dịch vụ LLM

- Chỉ dùng một client OpenAI-compatible; không thêm Gemini. Fake server kiểm tra stream, JSON mode, timeout, retry và cache cho chat không stream.
- `llm-cpu` chạy GGUF `qwen2.5-3b-instruct-q4_k_m.gguf`, chỉ publish `127.0.0.1:8080`; health check, `curl.exe` và client đều nhận phản hồi thật.
- Chủ đồ án xác nhận model thực tế dùng ở T08 và T09 là Qwen2.5-3B-Instruct, không phải 1.5B.
- Benchmark LLM được đo lại riêng ba lượt, không chạy lại embedding, reranker hay tập test; kết quả và định danh GGUF ở [hardware_report.md](./hardware_report.md) và [hardware_benchmark.json](../results/hardware_benchmark.json).

## T09: Prompt, citations và refusal threshold

Generated calibration artifacts: `results/calibration/metrics.json`, `results/calibration/predictions.jsonl`, and `index/calibration.json`.

| Threshold | Dev answerable | Precision | Recall | F1 | OOS rejected | OOS rejection rate |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.5800 | 200 | 0.8950 | 0.9800 | 0.9356 | 61/84 | 0.7262 |

- Threshold configuration: small/structure, hybrid RRF (`k=60`, `k_each=50`), reranker enabled (`top_n=10` chunks), 100 chunk candidates; OOS contains 54 held-out-law and 30 off-topic questions. Confusion counts: TP=196, FN=4, TN=61, FP=23. The dev recall floor of 0.9000 was met.
- Earlier T09 CLI checks covered five distinct dev questions and five off-topic questions. The five off-topic questions were rejected with `KHONG_DU_CAN_CU`; their top scores were 0.0000–0.0003, below τ.
- `python tasks.py lint` passed; `python tasks.py test` passed (40 tests).

### T08/T09 model and benchmark verification (2026-12-14)

- The verified local GGUF is `qwen2.5-3b-instruct-q4_k_m.gguf` (2,104,932,768 bytes). With the explicit llama-server alias removed, `/v1/models` derives its ID from the mounted GGUF path.
- Three sequential LLM-only measurements on this GGUF: prefill throughput 198.65565765527938 tokens/s; generation throughput 0.38583749507834497 tokens/s. Estimated single turn: 406.37545530184633 seconds = 1500/prefill + 150/generation + 10.059996185999989 seconds rerank. The rerank component is linearly scaled from the existing 20-pair hardware measurement; no reranker benchmark was rerun. First LLM repeat had a cold-start prefill.
- Five repeated CLI acceptance outputs are saved under `results/cli_acceptance/01.txt` through `05.txt`. Four citations matched their labelled article. Case 01 retrieved the labelled 15/2019/TT-BYT Điều 26 at rank 1 (0.9988), but the generated answer cited [2] 63/2014/NĐ-CP Điều 75; flag this citation/answer for review rather than counting it as a label match. Cases 02–05 cited their labelled articles.
