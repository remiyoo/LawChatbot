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

## 2026-12-14 (Day 4, Phase 0)

- OOS partition uses seed 42, grouping held-out questions by their single gold `law_key` recovered from `data/processed/questions.jsonl`; original OOS text and qids are unchanged, with only `oos_split` added.
- The saved calibration predictions contain the score and answerability labels needed to recalibrate without rerunning retrieval. They do not contain retrieved article lists, so five held-out FP examples are deferred.
- E3 article-level reranking is frozen pending owner approval; `rerank_candidate_mode` remains `chunk_top10`, and the existing E3 artifacts are preserved unchanged.
- The small-corpus question-filtered pool is saved as `data/processed/questions_pool_in_small.jsonl`; dev, test300, source pool, and corpus files are not regenerated.
- Corpus limitation: small consists of 256 target laws (10,947 articles; 91.6%) and 64 noise laws (1,004 articles; 8.4%), totaling 320 laws and 11,951 articles. Noise is 25% of the target-law count and 20% of all laws. Because construction focuses on target laws, small may be easier than the full corpus, but no full-corpus comparison has been run to establish this. E1–E3 results apply only to small.
- Refusal calibration: keep τ=0.58 after calibration on dev (200) plus oos_cal (42); dev recall=98%. On oos_eval, rejection was 26/42 (61.90%): off-topic 15/15 and held-out 11/27, leaving 16 held-out false positives. Held-out rejection is a known limitation. Do not adjust τ based on oos_eval.
- Pool eligibility: 1,293/2,150 questions (60.14%) have every labelled article in the small corpus.

## 2026-12-14 (Day 4, T10-T14 implementation)

- API persistence uses SQLite WAL and the pre-existing named `app_var` and `app_cache` volumes. Calibration is rejected with a clear error if the retrieval/data fingerprint or configured GGUF identity differs; no fallback threshold is used.
- The API exposes only internal Compose networking; the existing web and LLM host bindings remain on `127.0.0.1`. No Compose configuration was changed.
- Four initial greeting suggestions are temporary data-eligible examples only. Retrieval, citation correctness, and hallucination checks require authorized real-LLM acceptance and remain pending.
- Frontend implementation was pending because essential React/Vite ecosystem packages were not available in the npm cache. This dependency restriction is superseded by the owner's 2026-12-14 approval to access the Internet for development setup and approved packages/images; chatbot/runtime inference and RAG experiments remain offline.
- Historical status before the owner approval below (superseded 2026-12-15): T14 code and fake-client tests were ready, but official candidate generation required explicit real-LLM authorization and verification of the minimum 2 token/s condition. No generated fixture was written to the experimental output.

## 2026-12-14 (Internet access for development)

- The project owner approved Internet access for environment preparation, installing dependencies, downloading Docker base images, building the application, and consulting technical documentation. This explicitly supersedes the earlier Day 4 T10–T14 note that package downloads were blocked.
- Only dependencies and images needed by the approved architecture may be downloaded. Runtime chatbot requests and RAG experiments must remain offline after setup; no external LLM/inference API, Gemini, OpenAI, CDN, or remote font is permitted. Project/legal/user data must not be sent to external services.
- Do not download additional models or datasets without approval. Preserve `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` at runtime.

## 2026-12-14 (Day 4 acceptance continuation)

- Reproduced the conversation-switch race with a fake SSE stream before changing code: `selectConversation` replaced the active conversation's in-memory messages with a database snapshot that did not yet include the assistant message. The store now merges live/changed messages by ID while the snapshot is loading. Regression coverage verifies A → B → A, token continuation, no duplicate/cross-conversation message, final completion, and cancellation/truncated state.
- Removed sidebar search per `plan_1week.md`; retained date grouping and CRUD. Replaced the modal rename prompt with inline Enter/Escape handling. Added the required h2 tokens (`50px`/`56px`). Search mode and `/api/search` remain within plan scope.
- T14 previously emitted a fifth `meta` turn beyond the one-week four-turn limit. Removed only that turn; allowed four types and all source/provenance/filter/resume behavior are unchanged. No official conversation artifact or real LLM call was made.
- Validation: Python 58 passed, Python lint passed, Vitest 14 passed, frontend lint/TypeScript/build passed, API/web Docker builds passed, and normal/test-only Compose validation passed. `npm ci` ran in the web build container; 347 packages installed, 348 audited, 0 vulnerabilities.
- Separate `app_var` database test ran with UID 1000, WAL, 40 concurrent writes and 16 concurrent reads; a second tools-container run read all 40 persisted messages. It did not use or alter the real conversation DB.
- Isolated nginx/API fixture verified SSE order, `X-Accel-Buffering: no`, two token arrivals approximately 0.35 seconds apart, and LLM-down notice/search fallback. Fixture used a fake retriever/generator, not the real model or index. Browser screenshots are saved under `results/day4_acceptance/`; the chat/source image is a fake SSE fixture.
- `scripts/sse_check.py` was run through the isolated test nginx at port 3002; its search-mode result was `meta/status/status/sources/final` by 0.036s. This does not demonstrate token streaming; the separate fake-generation fixture supplies that evidence. Log: `results/day4_acceptance/sse/sse-check-search-fallback.log`.
- One allowed, single-query `/api/search` smoke through the existing web returned HTTP 500 before Retriever construction. At the time, the stored fingerprint was `9bc839dfb79895730373a561ec66a8898c6dd10b887564a658f39552acca3319`, current recomputation was `b35cbbd1a958bfda2feb9f4aaa88147d69af8aae903ba2e5765c4e9f110498c5`, and the exact mismatch cause was **UNKNOWN**. Preserve the original trace in `results/day4_acceptance/retrieval/real-retrieval-smoke-api.log`.
- Final integrity recheck: dev `5a31e5b6dcbbf95af48e9c121417e0d85dc1bd02ffd6e1348cf448d006a7ac84`, test300 `8c2c131a6e1db81731fcbf87621a31dd60a633697c9537f3294d32733432a2d9`, pool `87bb78ba3191eaa0523367e6eb8aa0218d3d9de33a4e974c572ca35e22bf928e`, OOS `1036d738e709055986a8eea1881012a7f307b0c2830fbe189270da6fe23f0bec`, and small corpus `556d122032f59b5aa3d56a0dfb4dc821352ab40085c93bf79cb93966398e4cbf` all match `results/splits.json`. Calibration artifact SHA-256 is `2386fed062c9f0f805b65ee822cec599e755734ae875e92315b36f97b6d21cd1`; it matches the previously recorded `2386fe…d21cd1` identity. No calibration/data artifact was modified.
- The ignored `test.py` and its `.gitignore` rule were not changed or executed; their provenance remains **UNKNOWN**. No production service was replaced or stopped, no LLM container was started, and no commit was created.

## 2026-12-15 (Day 4 calibration metadata correction)

- A–D reconstruction resolved the prior UNKNOWN: T09 used the historical OOS hash and retrieval config without `rerank_candidate_mode`; Part 0.2 added `oos_split` without updating `config_sha256`, and current YAML includes `rerank_candidate_mode: chunk_top10`. Case D reproduced T09 `9bc839…3319`; case A reproduced the runtime `b35cbb…98c5`. Retrieval/rerank selection and scoring code is unchanged for the approved top-10 mode.
- Docker daemon was available, but API/web/LLM containers were stopped. The fingerprint was verified in the Linux tools image using runtime config, data hashes, manifest and model-file metadata only; no model weights were loaded and no Retriever initialized.
- Metadata-only migration synchronized `index/calibration.json` and `results/calibration/metrics.json`; both now have SHA-256 `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a` (before: `2386fed062c9f0f805b65ee822cec599e755734ae875e92315b36f97b6d21cd1`). `τ=0.58`, metrics/counts, split membership and `predictions.jsonl` remain unchanged. No retrieval or calibration rerun occurred.
- Source fingerprint, current fingerprint, both OOS hashes, T09 commit, migration method and accepted limits are recorded in the calibration artifacts. Accepted limits: no historical reranker weight content hash and no historical OOS JSONL for independent row comparison.
- `python tasks.py lint` passed; `python tasks.py test` passed with 63 tests, including five new metadata-migration regression cases. Runtime calibration validation remains enabled. Real retrieval acceptance is **PENDING** until the owner authorizes a post-migration smoke test. No production service or LLM was started.

## 2026-12-15 (post-migration real retrieval smoke)

- Owner-authorized request reused the historical query `Câu hỏi thử nghiệm tra cứu luật`, with `k=5`; exactly one POST `/api/search` was sent through web/nginx. It returned HTTP 500 after 0.238 seconds. No retry, chat request, browser check, source change, or manifest/config change followed.
- Calibration validation **passed** with the migrated fingerprint. The next stage, `Retriever` initialization, failed in `load_index_manifest`: `config_fingerprint(retrieval_settings, embedding.model_path)` did not match the small/structure manifest's `config_sha256` (`Index manifest is stale: retrieval configuration changed.`). No retriever result was produced; embedding and reranker were not loaded. The exact differing config inputs were not investigated in this acceptance turn.
- `/api/health` and `/api/config` returned HTTP 200; LLM remained down. API and web started for this test were stopped afterward; no OOM occurred. Chat fallback and browser acceptance are **BLOCKED** pending owner review and authorization of a follow-up.
- Protected SHA-256 values for dev, test300, pool, OOS, small articles, structure chunks, saved predictions, `index/calibration.json`, and `results/calibration/metrics.json` all match the pre-test values. Calibration artifacts remain equal at SHA-256 `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a`; fingerprint `b35cbbd1a958bfda2feb9f4aaa88147d69af8aae903ba2e5765c4e9f110498c5`; `tau=0.58`. Machine evidence: `results/day4_acceptance/retrieval/real-smoke-integrity-after.json`.

## 2026-12-15 (Day 4 index-only fingerprint fix and acceptance)

- Approved fix changes only index fingerprint payload construction: omit top-level `rerank_candidate_mode` from a copied mapping; keep serialization/SHA-256 and all other retrieval settings. Missing mode and `chunk_top10` are supported; unsupported modes raise. Calibration fingerprint/validation remain unchanged. No manifest, config, calibration, index, or protected data was edited/rebuilt.
- Regression coverage added in `tests/backend/test_index_fingerprint.py`. `python tasks.py lint` passed (73 files formatted); `python tasks.py test` passed (**72 passed**). Static preflight confirmed small/structure fingerprint `107869ffe82bfcee6d0d30f57202575e8c90e5e07a6f28e721477a1417094ad6` matches its manifest; calibration fingerprint `b35cbbd1a958bfda2feb9f4aaa88147d69af8aae903ba2e5765c4e9f110498c5`, `tau=0.58`, calibration artifacts, chunk SHA/count and required artifacts/GGUF metadata all match.
- Tiny/structure remains a known manifest mismatch and was not changed. Integrity limitations remain: index validation hashes chunk input/config and checks chunk count but does not verify BM25/FAISS/metadata artifact content checksums; resumability checks their presence plus chunk/config hashes. Embedding and reranker cache keys use model fingerprints based on file metadata (embedding also hashes config.json), not full weight-content hashes. These limitations are documented, not modified.
- Rebuilt API image only, then sent exactly one real `/api/search` and one real `POST /api/chat` through nginx; both HTTP 200. Search initialized Retriever and returned 5 results across 5 laws; the historical query has no gold label, so no quality or gold-rank claim is made. Chat persisted conversation `4cc2c3f9-7227-4ec5-ab8d-1d4d02533578`, emitted real sources, `llm_unavailable`, and `search_mode` final, with zero LLM token events. No more than two retrieval requests were made.
- Browser verified welcome + LLM-unavailable notice and real conversation sources/history through refresh, with no JS/page errors and no extra search/chat POST. A separate citation-triggered source drawer could not be opened because fallback output has no citations; that check remains **PENDING**.
- Hashes before/after match for dev, test300, pool, OOS, small corpus, structure chunks, saved predictions, both calibration artifacts, small fixed/structure manifests, tiny/structure manifest and index registry. API/web started for this acceptance were stopped (exit 0); LLM stayed Exited. No volumes/cache were deleted, no benchmark or Day 5 task was run. Evidence is in `results/day4_acceptance/index/`, `results/day4_acceptance/retrieval/`, and `results/day4_acceptance/sse/`.

## 2026-12-15 (T14 external candidate dataset and human review)

- Chủ đồ án phê duyệt thay đổi phương pháp T14: ChatGPT GPT-6.2 chỉ ở giai đoạn chuẩn bị dataset ứng viên; runtime chatbot và thực nghiệm RAG vẫn offline. Các ghi nhận trước đây cấm toàn bộ LLM ngoài được hiểu là trước phê duyệt và được ghi đè trong phạm vi hẹp này. Trong lượt triển khai hiện tại không gọi LLM local/API; dùng file ứng viên chủ đồ án đã cung cấp.
- Validation độc lập của `conversations_raw.jsonl`: 60 bản ghi, 18 dev/42 test, đúng bốn loại lượt, **0 lỗi**. Đã kiểm tra schema, source qids, dev chỉ lấy từ filtered pool, test chỉ lấy test300, qids không giao giữa split, gold khớp nguồn và tồn tại trong small corpus, OOS dev/test đúng cal/eval, follow-up qua filter hiện hành và provenance khai báo external GPT-6.2. Provenance là metadata do artifact khai báo; không có bằng chứng API call để xác minh độc lập nguồn sinh.
- Giữ nguyên file ở repo root; sao chép byte-identical sang `data/processed/conversations_raw.jsonl`. SHA-256 cả hai `6163cdaf60eab05dc29359748d839b7faafbd6f8fd78235ed9e5c146faf7650d`. Report validation và hashes nguồn: `results/t14_candidate_validation.json`.
- Sửa generator local để topic-switch chỉ lấy câu hỏi cùng split (dev từ filtered pool, test từ test300); generator local vẫn dùng được khi được duyệt. Thêm validator và công cụ duyệt/resume; không sửa candidate content/gold, không tự đánh dấu đã duyệt. Final chỉ xuất sau khi con người chấp nhận 6 dev/14 test.
- Đối chiếu 71 protected input/index/calibration/E1–E3 artifact với baseline `results/t14_protected_hashes_before.json`: **toàn bộ khớp**, không có file thiếu; kết quả sau lưu tại `results/t14_protected_hashes_after.json`. Lint PASS; toàn bộ Python tests **78 passed**. T14 human review/export vẫn **PENDING** (chưa duyệt 6 dev/14 test, chưa tạo final dataset). Không bắt đầu Ngày 5 hoặc commit.

## 2026-12-15 (Day 4 T14 freeze and UI refinement)

- Bản ghi pending ở mục trên mô tả đúng trạng thái trước khi hoàn tất review và được thay thế bởi kết quả này. Final dataset đã được đối chiếu với progress; chỉ metadata review khác candidate, không có chỉnh sửa follow-up hoặc loại hội thoại. Hash và counts có thẩm quyền nằm trong `results/t14_final_dataset_freeze.json`; protected-file comparison nằm trong `results/day4_acceptance/ui_refinement/integrity-after.json`.
- Chủ đồ án chấp thuận giao diện chat bo góc, lấy cảm hứng từ ChatGPT nhưng có nhận diện riêng cho pháp luật Việt Nam; lựa chọn này thay thế yêu cầu vuông góc cũ trong §4.4. `web/src/styles/tokens.css` định nghĩa radius scale; API, retrieval, model và dataset không đổi.
- Giao diện được kiểm tra bằng browser fixture cô lập: welcome/LLM-unavailable, cuộc trò chuyện, citation/source drawer, menu lịch sử, mode search, refresh history, streaming/stop và mobile. Tất cả request sau khi cài fixture interception dùng fetch giả; không có request API thực trong giai đoạn đó, không search/retrieval thật và không nạp LLM. Trước khi fixture được cài, log ghi nhận chỉ các GET đọc config/history/health; không có POST search/chat. Evidence và screenshot: `results/day4_acceptance/ui_refinement/`.
- Python lint và test, frontend lint/Vitest/typecheck/build, cùng protected-file SHA comparison đã hoàn tất; trạng thái và số liệu được lưu trong `results/day4_acceptance/ui_refinement/verification-summary.json`. Browser measurements/errors nằm trong `browser-fixture-evidence.json`.
- **DỪNG:** chưa hoàn tất thao tác thử tay theo cổng Ngày 4; fixture không được tính là retrieval acceptance. Không bắt đầu Ngày 5, không gọi LLM, không chạy benchmark và không commit.

## 2026-12-15 (Day 4 UI bugfix và repository audit)

- Chấp nhận lazy creation cho chat mới: chưa persist đến khi có câu hỏi hợp lệ; history chỉ ẩn `message_count == 0`, giữ hội thoại user-only/streaming và tương thích summary cũ chưa có count.
- Lưu notice, response mode/reason, completion state và measured timings trong `trace_json` hiện hữu; không migration/schema change. Metadata phải được khôi phục khi đổi hội thoại và reload.
- UI timings giữ nguyên giá trị backend, kể cả 0, nhưng dùng nhãn tiếng Việt; bỏ corpus label nội bộ khỏi header, giữ snapshot year/API config.
- Nghiệm thu UI lượt này chỉ bằng isolated browser fixtures. Không real retrieval, LLM, DB writes, benchmark hay E1–E3. SHA-256 của 76 protected files vẫn khớp baseline.
- Worktree audit là read-only. Các duplicate log/helper cleanup và cách chia commit chỉ là proposal; không xóa, move, stage hoặc commit. Giữ nguyên các lỗi lịch sử và evidence.
- **DỪNG:** real generated answer, citation correctness với model thật, suggestion verification, thao tác thử tay Day 4 và cleanup vẫn pending; không bắt đầu Day 5.

## Current cleanup and pre-commit decisions

- Grouped 89 root-level acceptance files into the requested evidence directories; SHA-256 before/after matches for all 89. Three byte-identical duplicate pairs and intermediate screenshots/logs are retained under `results/day4_acceptance/archive/`; no file was deleted. The detailed path map is retained locally and excluded from Git.
- Left `results/day4_acceptance/compose-sse-test.yml` and `nginx-sse-test.conf` at their original paths. The Compose file parses, but the resolved bind source is the missing nested path `results/day4_acceptance/results/day4_acceptance/nginx-sse-test.conf`. Do not treat this fixture as executable until its path is reviewed; it was not started or modified.
- Added only two narrow ignore rules: root `/conversations_raw.jsonl` and `/results/day4_acceptance/archive/`. This keeps the local candidate and superseded evidence out of accidental commits without ignoring the whole `results/` tree. Review progress remains visible/unignored; the existing `test.py` rule was not changed.
- The owner's current UI changes are present in `MessageList.tsx`, its numeric-persisted-flag test, and `app.css`; the desktop sidebar toggle remains. The owner confirms those two fixes work. The web source tree is untracked, so an owner-only Git diff cannot be independently isolated; the backend origin of numeric flags remains unverified.
- Current checks: Python lint/format PASS (78 files formatted), Python tests **80 passed**, frontend ESLint PASS, Vitest **27 passed in 7 files**, TypeScript and production build PASS, application Compose config PASS. Machine-readable result: `results/day4_acceptance/verification/validation-summary.json`.
- Protected files remain **76/76** unchanged; T14 candidate/final hashes match the freeze record; calibration artifacts remain byte-identical at `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a`.
- Acceptance distinctions: mocked browser fixtures PASS; owner-confirmed UI bug fixes PASS for those fixes only; previous real retrieval/search fallback PASS; generated-answer/citation correctness and overall manual Day 4 acceptance remain **PENDING**. T14 remains frozen/complete. Day 4 is not marked complete.
- No stage/commit, API/web runtime startup, LLM call, real retrieval, benchmark, data/index/calibration mutation, or Day 5 work occurred in this cleanup.
