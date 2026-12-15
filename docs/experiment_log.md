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

## Day 4 Phase 0 (2026-12-14; no retrieval/rerank rerun)

- OOS was split deterministically with seed 42. Held-out questions were grouped by `law_key` recovered from the original processed labels, then greedily assigned by decreasing group size; 27 held-out questions and 15 off-topic questions are in each half. `results/splits.json` stores the new OOS hash and per-half counts.
- Calibration used saved scores only: fit on dev=200 plus oos_cal=42. Old τ=0.5800; new τ=0.5800. Fit metrics: precision=0.9655, recall=0.9800, F1=0.9727, oos_cal rejection=35/42. On oos_eval: held-out rejected 11/27, off-topic rejected 15/15. Confusion using answerable dev and OOS eval: TP=196, FN=4, TN=26, FP=16.
- Five held-out FP examples are deferred because `results/calibration/predictions.jsonl` has scores but no retrieved article lists; no retrieval was rerun.
- From pool=2,150, questions with every label present in small: 1,293 (60.1395%). Per-document-type eligible question counts are in `results/day4_phase0.json`; filtered JSONL: `data/processed/questions_pool_in_small.jsonl`.
- E3 article_top10 experiment is frozen. `rerank_candidate_mode: chunk_top10` remains the default; old E3 result files were not changed.
- Integrity checks: dev, test300, pool, and small-article hashes match their prior `results/splits.json` hashes. Full machine-readable counts and hashes: `results/day4_phase0.json`.

## Day 4: T10-T14 implementation status

- T10 API implementation provides CRUD, SQLite WAL persistence, calibration/GGUF checks, health/config/search, and SSE chat with queueing, timeout, cancellation persistence, and LLM-down fallback. This continuation adds HTTP acceptance tests using `httpx.AsyncClient`; client disconnect is exercised through a local Uvicorn test server.
- Continuation test results: `python tasks.py test` 58 passed (54-test audit baseline); `python tasks.py lint` passed. The added HTTP tests cover success, queued generation, timeout, exception, client disconnect, truncated persistence, semaphore release, and follow-up requests. A separate DB in named volume `app_var` was written as UID 1000, verified WAL with concurrent 40 writes/16 reads, then reopened from a separate tools container with all 40 messages intact.
- T11-T13 are implemented; the former note that no React app existed described the earlier initial report and is superseded. The sidebar search box was removed per the week plan; inline rename, grouping, and CRUD remain. `npm ci` installed 347 packages in the Node container; 348 audited, 0 vulnerabilities. ESLint, TypeScript, 14 Vitest tests, Vite build, and Docker web build passed.
- T14 now produces exactly four turns/types (`standalone`, `follow_up`, `topic_switch`, `out_of_scope`), with the `meta` fifth turn removed. Fake-client tests pass. No official `conversations_raw.jsonl` was generated; real execution/filter rates remain pending.
- Browser acceptance used the updated web image on an isolated test port: widths 360/768/1280 had no horizontal overflow; DM Sans/Montserrat loaded locally; no external resource requests were observed. Chat/source screenshot uses a fake SSE fixture. Screenshots and raw logs are in `results/day4_acceptance/`.
- An isolated nginx/API fixture emitted SSE events in order; `X-Accel-Buffering: no` was returned and token chunks arrived about 0.35 seconds apart. A second fixture request emitted the LLM-down notice and search fallback.
- Ran `scripts/sse_check.py` through the isolated nginx port 3002; it returned `meta/status/status/sources/final` within 0.036 seconds on `mode=search` (no token expected). Log: `results/day4_acceptance/sse/sse-check-search-fallback.log`; token timing is evidenced by the separate streaming fixture test, not this script.
- One single-query runtime `/api/search` smoke through the existing web returned HTTP 500 before Retriever construction because stored calibration fingerprint `9bc839…3319` differs from the current computed fingerprint `b35cbb…98c5`. Dev, OOS, and index chunk hashes match. No recalibration or artifact/config change was made; real retrieval/chat acceptance remains blocked and the exact fingerprint input provenance is unknown.
- No benchmark, `--final` evaluation, E1–E3 rerun, or real LLM request was run. Rechecked dev, test300, pool, OOS, and small-corpus hashes against `results/splits.json`; all match. `index/calibration.json` SHA-256 is `2386fed062c9f0f805b65ee822cec599e755734ae875e92315b36f97b6d21cd1` and matches the previously recorded prefix/suffix; `τ=0.58` and `chunk_top10` remain unchanged. See [day4_report.md](./day4_report.md) and [decisions.md](./decisions.md).
## 2026-12-15 — Day 4 calibration fingerprint metadata correction

- Read-only A–D reconstruction confirmed T09 fingerprint `9bc839dfb79895730373a561ec66a8898c6dd10b887564a658f39552acca3319` (historical OOS hash + retrieval config without `rerank_candidate_mode`) and current runtime fingerprint `b35cbbd1a958bfda2feb9f4aaa88147d69af8aae903ba2e5765c4e9f110498c5`. Root causes: Part 0.2 changed the OOS file hash by adding `oos_split` without updating `config_sha256`; the current YAML includes `rerank_candidate_mode: chunk_top10`. The latter does not alter retrieval code behavior.
- Verified the current fingerprint in the existing Linux tools image without loading model weights or initializing Retriever. Per approved scope, migrated only calibration metadata; `index/calibration.json` and `results/calibration/metrics.json` now match at SHA-256 `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a` (before: `2386fed062c9f0f805b65ee822cec599e755734ae875e92315b36f97b6d21cd1`). Preserved `tau=0.58`, metrics/counts, split membership and all 284 saved predictions; no retrieval or recalibration was run.
- Owner-accepted provenance limitations are recorded in the artifacts: no historical reranker weight content hash and no historical OOS JSONL for independent row-by-row comparison. Real retrieval acceptance remains **PENDING** until a post-migration smoke test is explicitly authorized.
- Regression validation: `python tasks.py lint` passed; `python tasks.py test` passed (63 tests, including five added metadata migration cases and existing runtime fingerprint rejection). Logs: `results/day4_acceptance/calibration/metadata-migration-lint.log`, `results/day4_acceptance/calibration/metadata-migration-tests.log`.

## 2026-12-15 — Post-migration real retrieval smoke attempt

- Recreated API and web containers from the current images; started only `api` and `web`. The LLM container remained Exited. `/api/health` and `/api/config` through nginx both returned HTTP 200; health reported LLM down, index loaded, embedding loading, reranker disabled. Config reported profile `cpu`, GGUF `qwen2.5-3b-instruct-q4_k_m.gguf` (2,104,932,768 bytes), corpus `small`, snapshot year 2021.
- Reused the prior failed smoke query `Câu hỏi thử nghiệm tra cứu luật`, with `k=5`, and sent exactly one real `POST /api/search`. Result: HTTP 500, wall-clock 0.238s (failed request time only; not a retrieval measurement or benchmark). Calibration validation passed; Retriever initialization failed in `load_index_manifest` because current retrieval configuration fingerprint differs from the small/structure manifest. No embedding/reranker load or search results. Stack: `results/day4_acceptance/retrieval/real-smoke-search-api-failure.log`; response: `results/day4_acceptance/retrieval/real-smoke-search-response.json`.
- No retries, source/config/index changes, retrieval reruns, chat SSE calls, or browser checks. C and D are **BLOCKED**. API/web were stopped after the attempt; LLM remained off.
- Post-request SHA-256 checks all match baseline for dev, test300, pool, OOS, small articles, structure chunks, saved predictions, and both calibration artifacts. Calibration artifacts remain identical at `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a`; `tau=0.58`, fingerprint `b35cbbd1a958bfda2feb9f4aaa88147d69af8aae903ba2e5765c4e9f110498c5`. Evidence: `results/day4_acceptance/retrieval/real-smoke-integrity-after.json`.

## 2026-12-15 — Index-only fingerprint fix and real acceptance

- Updated only `src/legalrag/retrieval/index.py`: index fingerprinting now ignores the top-level `rerank_candidate_mode` using a copied settings mapping, without mutating input or changing serialization/SHA-256. Unsupported candidate modes still fail; calibration fingerprinting/validation is unchanged. No config, manifest, calibration artifact, index, or protected dataset was changed.
- Added `tests/backend/test_index_fingerprint.py`; lint PASS (73 Python files formatted), tests PASS (**72 passed**). Static preflight: small/structure fingerprint `107869ffe82bfcee6d0d30f57202575e8c90e5e07a6f28e721477a1417094ad6` matches manifest; calibration fingerprint remains `b35cbbd1a958bfda2feb9f4aaa88147d69af8aae903ba2e5765c4e9f110498c5`, `tau=0.58`; 16,070 chunk count and SHA-256 match; required BM25, FAISS, chunk metadata and GGUF metadata are present/valid. Tiny/structure manifest mismatch remains intentionally unchanged.
- Index integrity limitation: manifest validation checks chunk SHA, config fingerprint and count, not the content hashes of BM25/FAISS/chunk-metadata artifacts; resume checks those artifacts exist plus chunk/config fingerprints. Embedding/reranker cache keys use file-metadata model fingerprints (embedding also includes `config.json` content), not full weight-content hashes. No cache/checksum behavior was changed.
- Rebuilt API only; web image was reused and LLM stayed down. Health/config via nginx returned 200. One real `/api/search` (`k=5`, historical query) returned 200 and 5 sources across 5 laws; no gold label exists for this query. Cold wall-clock 20.755s; internal retrieve 1153.075ms, rerank 13693.703ms, total 14846.863ms; smoke timings are not benchmark results.
- One real `POST /api/chat` in `qa` mode reused the query and a dedicated conversation (`4cc2c3f9-7227-4ec5-ab8d-1d4d02533578`). SSE order: `meta`, four `status` events, `sources`, `notice`, `final`; `llm_unavailable` notice, `search_mode` final, zero token events, five sources identical to search, and persisted conversation/assistant message (GET history 200). Wall-clock 1.102s; internal retrieve 3.520ms, rerank 0.681ms, total 60.469ms (warm/cache). Exactly two real retrieval requests total.
- Browser verified welcome and LLM-unavailable notice, actual search-fallback sources and history after refresh; no JS/page errors and no extra retrieval POST. Citation source drawer was not triggerable because fallback final contained no citations; mark **PENDING**, not failed. Screenshots: `results/day4_acceptance/retrieval/index-fingerprint-welcome.png`, `results/day4_acceptance/retrieval/index-fingerprint-real-search-browser.png`.
- Before/after SHA-256 matched for dev, test300, pool, OOS, small corpus, structure chunks, saved predictions, calibration artifacts, small fixed/structure manifests, tiny/structure manifest and index registry. Calibration artifacts remain identical at `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a`. API/web exited cleanly after acceptance; LLM remained Exited; no cache/volume deletion, benchmark, `--final`, E1–E3, T14, or Day 5. Raw evidence and hashes are in `results/day4_acceptance/index/`, `results/day4_acceptance/retrieval/`, and `results/day4_acceptance/sse/`.

## 2026-12-15 — T14 external candidate validation and review tooling

- Owner-approved T14 method uses ChatGPT GPT-6.2 only during candidate-dataset preparation. The 60-row candidate file was supplied by the owner; no local LLM or external API was called in this integration task. Chatbot runtime and RAG experiments remain offline.
- `scripts/validate_conversations.py` reports 60 candidates, 18 dev/42 test, **0 validation issues**. It checked the four-turn order and schema; source qids against filtered dev pool/test300; no cross-split qid reuse; source/gold equality and gold membership in small corpus; OOS cal/eval assignment; current follow-up filter; external model provenance and pending review status. Evidence: `results/t14_candidate_validation.json`.
- Preserved root `conversations_raw.jsonl`; copied byte-identically to `data/processed/conversations_raw.jsonl`, SHA-256 `6163cdaf60eab05dc29359748d839b7faafbd6f8fd78235ed9e5c146faf7650d`. This is candidate input only, not a human-reviewed final set.
- Fixed local generator split isolation: dev topic-switch questions are selected only from filtered pool; test topic-switch questions only from test300. Local generation support is retained. Added stdlib validator and host review/resume tool; the latter records edit/discard reasons, checks candidate-file SHA on resume, and exports only after explicit human acceptance of 6 dev/14 test.
- Regression coverage includes topic-switch split isolation, external provenance accept/reject, source/gold validation, follow-up filtering, review pause/resume, edit/discard reasons and export thresholds. `python tasks.py lint`: PASS (78 Python files formatted). `python tasks.py test`: **78 passed**.
- Protected data/index/calibration/E1–E3 hashes were captured before integration in `results/t14_protected_hashes_before.json`; final comparison is recorded in the corresponding after report. No LLM, benchmark, calibration, index rebuild, commit, manual review, or Day 5 task was run. Human approval of 20 candidates remains **PENDING**.

## 2026-12-15 — T14 freeze and rounded UI fixture acceptance

- Frozen T14 output was independently checked against the candidate and review progress. The generated record `results/t14_final_dataset_freeze.json` is authoritative for candidate/final hashes, validation counts, split counts, review metadata and limitations. The final differs only by accepted-review metadata; no conversation content or gold was edited.
- Protected input/index/calibration/E1–E3 hashes were recomputed against the 76-file pre-UI baseline. All matched; details and per-file SHA-256 values are in `results/day4_acceptance/ui_refinement/integrity-after.json`.
- Owner-approved rounded, ChatGPT-inspired but Vietnamese legal-chat styling is reflected in the radius token scale and responsive CSS. `docker compose build web` passed frontend lint, all 19 Vitest tests, TypeScript check and production build. `python tasks.py lint` passed; `python tasks.py test` passed all 78 tests. Summary: `results/day4_acceptance/ui_refinement/verification-summary.json`.
- Browser acceptance used only mocked API responses after installing fetch interception before application reload. It covered welcome/LLM unavailable, history, citations/source drawer, sidebar menu, mode value, fixture chat streaming/final and stop/truncated behavior, refresh, and mobile sidebar. No real search/retrieval or LLM call occurred. A pre-interception page load produced read-only GETs for config/history/health only; no POST search/chat. Console/page errors on the monitored fixture reload were zero. Full evidence and screenshots: `results/day4_acceptance/ui_refinement/browser-fixture-evidence.json`.
- The mobile viewport check requested `390×844` and measured a `390`-pixel CSS/document width with `scrollWidth == clientWidth`; no horizontal overflow. The responsive screenshot is fixture evidence only.
- **Still pending:** owner’s manual Day 4 acceptance with real questions; this fixture run does not satisfy it. No Day 5 task, benchmark, `--final`, LLM call, or commit was performed.

## 2026-12-15 — Day 4 UI bugfix fixture and repository audit

- Implemented lazy conversation creation and a selection revision guard; added `message_count` to history summaries and hide only genuinely empty entries. Persisted response mode, notices, reason, completion state and backend timings in existing trace JSON; no DB migration/schema change.
- Corrected timing presentation using Vietnamese labels without dropping backend-provided zero values; removed the Small/Tiny corpus label while retaining snapshot year. Added desktop sidebar collapse/reopen without draft loss and preserved the mobile overlay.
- Python lint PASS and Python tests **80 passed**. Frontend lint, TypeScript check and production build PASS; Vitest **26 passed across 7 files**. Browser fixture used mocked API responses only; 10 New chat clicks caused 0 creates, first valid send caused one chat request, and the fixture verified stop/truncated state, history metadata, mode selection, rename/delete mock, responsive sidebar and refresh. Browser acceptance and integrity evidence: `results/day4_acceptance/ui_bugfix/acceptance.json`.
- Desktop collapsed screenshot: `results/day4_acceptance/ui_bugfix/desktop-sidebar-collapsed-stable.png` (1366×900). Mobile overlay screenshot: `results/day4_acceptance/ui_bugfix/mobile-sidebar-open-390.png` (390×844; `scrollWidth == clientWidth`). Existing source drawer fixture evidence remains at `results/day4_acceptance/ui_refinement/03-source-drawer.png`.
- Recomputed hashes for the 76-file protected baseline: **76 matched, 0 changed, 0 missing**. Read-only SQLite aggregate: 31 conversations total, 25 with messages, 6 empty; no message contents read and no records/volumes changed.
- Repository snapshot: 18 modified tracked, 0 staged, 162 untracked (2,297,997 bytes), 209 ignored; no individual untracked file ≥1 MiB. Three pairs of evidence logs were byte-identical; `check_split.py` is an unreferenced one-off helper except for the preflight status log. Cleanup savings are a proposal only; no file moved or deleted. Existing API/web containers remained running; the temporary port-3001 fixture container was stopped; LLM stayed exited.
- **PENDING:** real LLM CPU performance, real generated-answer/citation acceptance, suggestion verification, manual Day 4 acceptance and owner approval of cleanup/commit grouping. Day 5 not started; no commit.

## Current repository cleanup and pre-commit verification

- Baseline snapshot: branch `main` ahead 5; 18 modified tracked files, 0 staged, 162 untracked, 248 ignored, and 91 evidence files directly under `results/day4_acceptance/`. The detailed status and source-hash inventory is retained locally and excluded from Git.
- Moved 89 evidence files into backend, calibration, index, retrieval, SSE, verification, and archive categories. All 89 destination hashes equal their source hashes; three byte-identical duplicate pairs and intermediate artifacts were preserved in archive. No files were deleted. The path map records the two fixture files left at root and all old/new paths.
- After cleanup: 18 modified tracked files, 0 staged, 149 untracked, 270 ignored; the evidence root contains only `README.md` and the deferred SSE fixture pair. The three updated documents have 49 valid evidence targets and one intentionally documented missing Compose bind target; no stale old root paths remain.
- `compose-sse-test.yml` remains syntactically valid but resolves its bind source to a nonexistent nested path; the pair was left unchanged and no fixture service was started. `check_split.py` was not moved.
- Protected baseline: **76/76 matched**, 0 changed/missing. The T14 candidate and final dataset still match their freeze-record hashes; calibration files remain identical at `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a`.
- Verification: `python tasks.py lint` PASS (78 files formatted); `python tasks.py test` PASS (**80 passed in 15.08s**); `docker compose build --no-cache --progress plain web` PASS (ESLint, **27 Vitest tests / 7 files**, `tsc --noEmit`, Vite production build); `docker compose config --quiet` PASS. Results and raw logs are under `results/day4_acceptance/verification/`.
- The owner-confirmed UI fixes are visible in current source; current frontend validation passes. These are distinct from the mocked browser fixture acceptance and from the previous real retrieval/search-fallback acceptance. Real generated-answer/citation acceptance and overall Day 4 manual acceptance remain **PENDING**.
- Narrow ignore rules now cover only root `conversations_raw.jsonl` and `results/day4_acceptance/archive/`; review progress remains unignored and the existing `test.py` rule is unchanged. No API/web runtime, LLM, real retrieval/reranking, benchmark, database migration, or Day 5 work occurred. No staging or commit.
