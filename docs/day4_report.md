# Báo cáo tiếp tục Ngày 4 — T10 đến T14

## Kết luận

T10 real retrieval/search fallback đã được nghiệm thu ở lượt trước; lượt hiện tại không chạy retrieval thật. T14 candidate validation, human-review freeze và giao diện bo góc đã hoàn tất. Python lint/test và frontend lint/Vitest/typecheck/build PASS; số liệu được ghi trong `results/day4_acceptance/ui_refinement/verification-summary.json`. Dataset hashes, counts và 76 protected-file comparison nằm trong `results/t14_final_dataset_freeze.json` và `results/day4_acceptance/ui_refinement/integrity-after.json`.

Browser acceptance hiện tại dùng fixture cô lập: welcome/LLM-unavailable, citation/source drawer, sidebar menu, mode `search`, persistence sau refresh, streaming/stop và mobile đã được kiểm tra; không có real retrieval hoặc LLM. Evidence: `results/day4_acceptance/ui_refinement/browser-fixture-evidence.json`. Ghi nhận real-retrieval acceptance cũ và source-drawer limitation ở các mục dưới đây được giữ làm lịch sử.

**Ngày 4 chưa hoàn tất.** Cổng thử tay với câu hỏi thật vẫn PENDING; browser fixture không thay thế retrieval acceptance. Không bắt đầu Ngày 5.

## 1. Lỗi được tái hiện và sửa

### Race khi chuyển hội thoại trong lúc stream

- **Tái hiện trước khi sửa:** `web/src/App.test.tsx` dùng fake SSE; gửi ở A, nhận token, chuyển B rồi quay lại A. Test đỏ tại assertion store cần 2 message nhưng chỉ còn 1 (`Expected 2 / Received 1`); bằng chứng: `results/day4_acceptance/sse/stream-before-fix-repro.log`.
- **Nguyên nhân:** `selectConversation` thay toàn bộ messages trong store bằng snapshot lấy từ API. Khi stream đang sinh, server snapshot chưa có assistant message; `updateMessage` chỉ cập nhật ID đã tồn tại nên phần assistant đang stream biến mất.
- **Sửa:** lúc tải lịch sử, hợp nhất snapshot server với message đang stream và các message được cập nhật trong thời gian request đang chạy, theo message ID. Token vẫn ghi theo conversation ID và assistant ID lấy từ `meta`.
- **Regression:** A → B → A trước `final`, token tiếp tục, không mất/trùng message, không rò nội dung sang B, final được phản ánh đúng; test riêng dừng stream xác nhận `truncated=true`, `streaming=false`.

### T14 có 5 lượt thay vì tối đa 4 theo plan tuần

- **Tái hiện:** assertion mới thất bại trước khi sửa vì generator còn trả loại `meta` ngoài bốn loại `standalone`, `follow_up`, `topic_switch`, `out_of_scope`; bằng chứng: `results/day4_acceptance/archive/t14-before-fix.log`.
- **Sửa:** bỏ duy nhất lượt `meta` cố định; không đổi nguồn, provenance, lọc, seed hay resume. Test kiểm tra đúng 4 loại theo thứ tự.
- Tại thời điểm báo cáo ban đầu, chưa có dataset ứng viên chính thức và không gọi LLM; dataset được chủ đồ án cung cấp và validation ở §9 diễn ra sau đó.

## 2. UI, token và chế độ

- Bỏ ô tìm kiếm sidebar cùng state/filter/CSS liên quan; giữ nhóm ngày, tạo mới, chọn và xóa.
- Thay `window.prompt` bằng đổi tên inline: Enter lưu, Escape hủy; có test.
- Thêm `--fs-h2: 50px`, `--lh-h2: 56px`, theo đúng token trong `plan_1week.md`.
- Giữ mode “Chỉ tìm điều luật” và `/api/search`: `plan.md` F05 và API plan cho phép; fallback search vẫn nguyên.
- Không sửa `.gitignore` hoặc `test.py`; nguồn gốc ignore rule và `test.py` vẫn **UNKNOWN**, file chỉ được đọc, không chạy.

## 3. T10 acceptance

| Acceptance | Trạng thái | Bằng chứng |
|---|---|---|
| HTTP success, event order, queued, timeout, exception | **PASS** | `tests/backend/test_api_http.py`, chạy bằng `httpx.AsyncClient` + ASGI transport; timeout/exception giải phóng semaphore và request kế tiếp thành công. |
| Disconnect HTTP và lưu truncated | **PASS** | Test dùng Uvicorn local trong container; client đóng stream sau token, DB test lưu phần đã sinh với `truncated=1`; request tiếp theo thành công. |
| SQLite concurrency/WAL trên `app_var` | **PASS** | DB test riêng dưới `/app/var`; runtime UID 1000; 40 ghi và 16 đọc đồng thời; `journal_mode=wal`; lần chạy container kế tiếp đọc đủ 40 message. Không đụng `app.db` thật, không xóa volume. |
| SSE qua nginx, token không bị buffer | **PASS với fixture** | Test-only Compose/nginx riêng; API dùng fake retriever/generator, không LLM. Event order `meta → status → sources → status → token → token → status → final`; hai lần nhận token cách nhau khoảng 0,35 giây. Header `Content-Type: text/event-stream`, chunked và `X-Accel-Buffering: no`. |
| LLM-down notice/fallback qua nginx | **PASS với fixture** | Request thứ hai phát `notice: llm_unavailable` rồi `final` của search, không có token. |
| Runtime health/config qua web đang chạy | **PASS** | `/api/health` và `/api/config` trả 200. Health: `degraded`, LLM `down`, index manifest `loaded`, embed `loading`. |
| Calibration validation sau migration | **PASS** | `/api/search` đi qua `_validate_calibration` trước khi khởi tạo Retriever; fingerprint hiện tại `b35cbb…98c5`, `τ=0.58`. |
| Khởi tạo Retriever / truy hồi thật | **PASS sau index-only fix** | Một request `/api/search` qua nginx trả HTTP 200; top-5 và timings ghi tại `results/day4_acceptance/retrieval/index-fingerprint-smoke-search-parsed.json`. Không có gold label cho query, nên không đánh giá gold rank/chất lượng. |
| Chat SSE fallback / persistence | **PASS** | Một request `/api/chat` trả HTTP 200; event order, notice `llm_unavailable`, search final, không có token, nguồn trùng search và GET conversation HTTP 200: `results/day4_acceptance/sse/index-fingerprint-chat-verified.json`. |
| Browser integration | **PASS có giới hạn** | Welcome, LLM-unavailable notice, sources thật, conversation history sau refresh và không có page/console errors; ảnh `results/day4_acceptance/retrieval/index-fingerprint-welcome.png`, `results/day4_acceptance/retrieval/index-fingerprint-real-search-browser.png`. Source drawer **PENDING**: không có citation trong fallback để mở drawer; không gửi thêm query. |
| T14 candidate dataset | **PASS** | 60 ứng viên, dev 18/test 42, 0 validation issue; `results/t14_candidate_validation.json`. |
| T14 human review/export | **PENDING** | Chưa có lựa chọn con người; chưa tạo `data/processed/conversations.jsonl`. |

### Calibration fingerprint diagnosis and metadata migration

- Tái tạo A–D bằng thuật toán fingerprint và serialization hiện có. Dùng config T09 không có `rerank_candidate_mode` cùng OOS hash lịch sử từ splits tại `690f9de`; case D khớp chính xác fingerprint nguồn `9bc839dfb79895730373a561ec66a8898c6dd10b887564a658f39552acca3319`. Case A dùng config/OOS hiện tại và khớp fingerprint runtime `b35cbbd1a958bfda2feb9f4aaa88147d69af8aae903ba2e5765c4e9f110498c5`. B/C lần lượt là `ee9aa96cfa7aa349232589167e91834a089ccc1ff7594497a5a0ae9a21be6834` và `ab21f136bab2df25bb5d7041e0ff5758be80bb670dbfd86847581ff6307309ed`. Bằng chứng payload/runtime: `results/day4_acceptance/calibration/calibration-fingerprint-diagnostic.json`.
- Hai nguyên nhân đã xác nhận: OOS SHA-256 đổi khi thêm `oos_split` nhưng script không tính lại `config_sha256`; YAML hiện tại thêm `rerank_candidate_mode: chunk_top10`. Code retrieval/reranker vẫn chọn top-10 chunks, nên trường YAML này không đổi hành vi; nó chỉ đổi payload fingerprint.
- Docker daemon hoạt động nhưng API/LLM containers đã dừng. Fingerprint `b35cbb…98c5` được xác minh trong Linux tools image bằng config, manifest, data hashes và model-file metadata; không load weights hay khởi tạo Retriever.
- Metadata-only migration: `index/calibration.json` và `results/calibration/metrics.json` được ghi đồng nhất, giữ `tau=0.58`, toàn bộ metrics/counts, GGUF và split membership. Fingerprint nguồn saved predictions được lưu riêng trong `provenance.fingerprint_migration`; `predictions.jsonl` không đổi. Không chia OOS lại và không chạy retrieval/calibration.
- SHA-256 calibration/metrics trước migration: `2386fed062c9f0f805b65ee822cec599e755734ae875e92315b36f97b6d21cd1`; sau migration: `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a`.
- Giới hạn được chủ đồ án chấp nhận: không có hash nội dung model weights lịch sử và không có OOS JSONL lịch sử để đối chiếu độc lập từng dòng. Giữ lazy initialization; `/health` có thể báo manifest `loaded` trong khi Retriever chưa được nạp.
- `scripts/sse_check.py` chạy qua nginx fixture tại port test 3002 và thành công; log `results/day4_acceptance/sse/sse-check-search-fallback.log` ghi `meta/status/status/sources/final` từ 0,033s đến 0,036s. Script dùng `mode=search`, nên không sinh token; bằng chứng token đến cách nhau ~0,35s là phép thử fixture riêng ở trên.

## 4. Frontend, browser và ảnh

- `docker compose build --no-cache web` chạy `npm ci`: 347 package được cài, 348 package được audit, 0 vulnerability. Không sửa manifest/lockfile hay nâng cấp dependency.
- Lint ESLint, TypeScript (`tsc --noEmit`), Vitest và Vite production build đều đạt.
- Browser trên web image mới tại port test 3001: document width bằng viewport tại 360/768/1280; không còn search input; DM Sans/Montserrat tải từ assets local; không thấy request tài nguyên ngoài. Rename inline Escape hoạt động.
- Ảnh đã lưu trong `results/day4_acceptance/`:
  - `results/day4_acceptance/archive/welcome.png` — màn hình chào.
  - `results/day4_acceptance/archive/chat-sources-fixture.png` — fake SSE, câu trả lời/citation/source drawer đều là fixture, không phải kết quả LLM.
  - `results/day4_acceptance/archive/sidebar-history.png` — sidebar/lịch sử; không tạo/xóa hội thoại thật trong browser.

## 5. Kiểm thử và build

- Baseline theo audit: Python 54 tests, Vitest 11 tests. Lượt này: `python tasks.py test` **58 passed**; Vitest **14 passed**.
- `python tasks.py lint`: pass (Ruff check và format check).
- Kiểm tra tiếp sau metadata migration: `python tasks.py lint` pass và `python tasks.py test` **63 passed** (58 trước thay đổi; thêm 5 regression cases). Logs: `results/day4_acceptance/calibration/metadata-migration-lint.log` và `results/day4_acceptance/calibration/metadata-migration-tests.log`.
- Sau index-only fingerprint fix: `python tasks.py lint` PASS (73 Python files formatted), `python tasks.py test` PASS (**72 passed**, gồm 9 trường hợp regression mới). Logs: `results/day4_acceptance/index/index-fingerprint-lint.log`, `results/day4_acceptance/index/index-fingerprint-tests.log`.
- `docker compose config --quiet`: pass; test-only Compose config: pass.
- `docker compose build api`: pass; `docker compose build --no-cache web`: pass.
- `nginx -t` trong nginx test container: pass.
- Raw test/build logs nằm trong `results/day4_acceptance/verification/`; logs API, SQLite, retrieval và SSE nằm trong các thư mục tương ứng. Xem `results/day4_acceptance/README.md` và path mapping để tra đường dẫn chi tiết.

## 6. Trạng thái dữ liệu, runtime và giới hạn

- Không thay đổi dev, test300, pool, OOS, corpus, `τ=0.58`, calibration artifact, model GGUF hoặc kết quả E1–E3; không chạy `--final`, benchmark, hay LLM.
- Một DB SQLite test nhỏ được giữ trong named volume `app_var` để chứng minh persistence; không chạm database hội thoại chính.
- API/web người dùng đang chạy không bị thay thế hay dừng. LLM container vẫn `Exited`. Các container test-only nginx/API và web test đã được dừng sau acceptance; container production API/web vẫn chạy.
- Hash integrity sau acceptance khớp baseline `results/splits.json`:

  | Artifact | SHA-256 hiện tại | Baseline |
  |---|---|---|
  | dev | `5a31e5b6dcbbf95af48e9c121417e0d85dc1bd02ffd6e1348cf448d006a7ac84` | khớp |
  | test300 | `8c2c131a6e1db81731fcbf87621a31dd60a633697c9537f3294d32733432a2d9` | khớp |
  | pool | `87bb78ba3191eaa0523367e6eb8aa0218d3d9de33a4e974c572ca35e22bf928e` | khớp |
  | OOS | `1036d738e709055986a8eea1881012a7f307b0c2830fbe189270da6fe23f0bec` | khớp |
  | small corpus | `556d122032f59b5aa3d56a0dfb4dc821352ab40085c93bf79cb93966398e4cbf` | khớp |
  | `index/calibration.json` và `results/calibration/metrics.json` | `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a` | hai artifacts giống nhau sau migration metadata |

  `τ=0.58` và `rerank_candidate_mode=chunk_top10` được xác nhận. Chỉ hai calibration metadata artifacts thay đổi ở migration trước đó; data, predictions và index artifacts không đổi trong lần sửa fingerprint này. Retrieval/chat acceptance hiện PASS theo §8; source drawer và duyệt tay T14 6-dev/14-test vẫn **PENDING**. Không bắt đầu Ngày 5.
- `docs/experiment_log.md` và `docs/decisions.md` ghi tiếp kết quả này; không commit trong lượt này.

## 7. Lần smoke thất bại trước index-only fix (lịch sử)

- Dùng lại query trong request lỗi lịch sử (`Câu hỏi thử nghiệm tra cứu luật`), đổi `k=5`; gửi đúng một POST qua nginx. HTTP 500 sau 0,238 giây wall-clock; đây là thời gian request lỗi, không phải retrieval timing hay benchmark.
- `/api/health` và `/api/config` qua web trả HTTP 200. Health báo LLM `down`, index `loaded`, embed `loading`, rerank `disabled`; config xác nhận profile `cpu`, GGUF `qwen2.5-3b-instruct-q4_k_m.gguf` (2.104.932.768 bytes), corpus `small`, snapshot 2021. Không đọc được top-5/gold/rank hay timing retrieval.
- Calibration validation đã vượt qua. Lỗi xảy ra kế tiếp trong `Retriever.__init__` → `load_index_manifest`, vì `config_fingerprint(retrieval_settings, embedding.model_path)` khác `manifest.config_sha256`. Retriever không khởi tạo xong; embedding/reranker không được nạp. Không xác minh sâu nguyên nhân config/manifest trong lượt acceptance này, không sửa và không retry.
- API/web được lượt này khởi động đã dừng; LLM vẫn Exited, không OOM. Chat fallback và browser check **BLOCKED**. Evidence: `results/day4_acceptance/retrieval/ (including the historical real-smoke logs)`.
- Integrity recheck sau request: dev, test300, pool, OOS, small articles, structure chunks, saved predictions và hai calibration artifacts đều khớp hash trước lượt này; hai calibration artifacts vẫn đồng nhất, fingerprint `b35cbbd1a958bfda2feb9f4aaa88147d69af8aae903ba2e5765c4e9f110498c5`, `τ=0.58`. Chi tiết và SHA-256: `results/day4_acceptance/retrieval/real-smoke-integrity-after.json`.

## 8. Index-only fingerprint fix và real acceptance

- **Code/test:** `src/legalrag/retrieval/index.py` loại duy nhất top-level `rerank_candidate_mode` khỏi bản sao payload index fingerprint; input không bị mutate, serialization/SHA-256 không đổi, mode chưa hỗ trợ bị từ chối. Calibration fingerprint và validation không đổi. `tests/backend/test_index_fingerprint.py` thêm regression cases. Kết quả: lint PASS, **72 Python tests PASS**.
- **Fingerprint/static preflight:** pre-fix index fingerprint `bfebcded3c9edb79bc313a468c9dc9ea7ac8e3d6b649455d33b28caae8155b60`; sau fix small/structure `107869ffe82bfcee6d0d30f57202575e8c90e5e07a6f28e721477a1417094ad6`, khớp manifest. Calibration fingerprint giữ nguyên `b35cbbd1a958bfda2feb9f4aaa88147d69af8aae903ba2e5765c4e9f110498c5`; `τ=0.58`; calibration artifacts byte-identical. Chunk SHA-256 `b6ea4fa4a37f8360290e1783bde81ec87cf74a90b98d8a33879198f2a08c74e7`, count `16070`; BM25/FAISS/chunk metadata hiện diện; GGUF metadata khớp. Không nạp model trong preflight.
- **Giới hạn preflight được giữ lại:** tiny/structure manifest vẫn mismatch (không sửa hoặc rebuild). Manifest kiểm tra hash chunks/config và chunk count nhưng không lưu/đối chiếu checksum nội dung file BM25/FAISS/chunk metadata; resume chỉ xác nhận các artifact đó tồn tại cùng hashes chunks/config. Embedding/reranker cache keys phụ thuộc model fingerprint, nhưng model weights fingerprint dựa trên tên tương đối/kích thước/mtime (embedding còn hash config.json), không hash nội dung weights; cache không phải integrity proof. Không thay đổi các cơ chế này.
- **Real `/api/search`:** API image được rebuild, web image không đổi; chỉ API/web khởi động, LLM vẫn Exited. `/api/health` và `/api/config` qua nginx HTTP 200; profile CPU, corpus small, snapshot 2021, GGUF `qwen2.5-3b-instruct-q4_k_m.gguf`, LLM down. Đúng một POST với query lịch sử và `k=5` trả HTTP 200; Retriever khởi tạo thành công, 5 hits thuộc 5 luật. Không có gold label cho query nên không suy luận gold/rank hay chất lượng.
- Top-5 thật: (1) `41/2019/QH14`, Điều 3 — `0.008007`; (2) `93/2015/QH13`, Điều 177 — `0.007347`; (3) `101/2015/QH13`, Điều 184 — `0.006613`; (4) `14/2019/QĐ-TTG`, Điều 15 — `0.005170`; (5) `115/2020/NĐ-CP`, Điều 9 — `0.005148`. Cold-start wall-clock `20.755 s`; retrieval nội bộ `1153.075 ms`, rerank `13693.703 ms`, total `14846.863 ms`. Đây là smoke test, không phải benchmark.
- **Real search fallback:** đúng một POST `/api/chat`, `mode=qa`, dùng conversation riêng `4cc2c3f9-7227-4ec5-ab8d-1d4d02533578`. SSE: `meta → status ×4 → sources → notice → final`; notice `llm_unavailable`, final `search_mode`, 0 token events, 5 nguồn trùng search. Conversation/assistant message được lưu; GET history HTTP 200. Wall-clock `1.102 s`; nội bộ retrieve `3.520 ms`, rerank `0.681 ms`, total `60.469 ms` (warm/cache). Tổng cộng đúng hai request retrieval thật; không gọi đây là benchmark.
- **Browser:** welcome screen và LLM unavailable notice đều hiển thị sau khi health chuyển `degraded`; mở/refresh lại conversation test hiển thị messages và sources thật. Không có page/console errors hoặc request search/chat mới sau refresh. Không thể xác nhận drawer riêng vì fallback không có citations để kích hoạt; giữ **PENDING**, không gửi thêm câu hỏi.
- **Integrity:** SHA-256 trước/sau khớp cho dev, test300, pool, OOS, small corpus, structure chunks, saved predictions, hai calibration artifacts, small fixed/structure manifests, tiny/structure manifest và index registry. Calibration artifacts đều `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a`. Chi tiết: `results/day4_acceptance/index/index-fingerprint-fix-hashes-before.log` và `results/day4_acceptance/index/index-fingerprint-fix-hashes-after.log`.
- **Kết thúc lượt acceptance trước:** API và web được lượt đó khởi động đã dừng với exit 0; `llm-cpu` vẫn Exited, không OOM. Không xóa volume/cache. Không sửa retrieval config, calibration, manifest, datasets, predictions hoặc index; không chạy E1–E3, benchmark, `--final`, hoặc Ngày 5. Các cập nhật T14 tiếp theo được ghi ở §9.

## 9. T14: dataset GPT-6.2, validation và công cụ duyệt

- **Phê duyệt và giới hạn:** chủ đồ án đổi phương pháp chuẩn bị dataset ứng viên sang ChatGPT GPT-6.2. Phạm vi này chỉ áp dụng ở giai đoạn chuẩn bị T14; runtime chatbot và thực nghiệm RAG vẫn offline. File đã được chủ đồ án cung cấp nên lượt này không gọi LLM local hoặc API ngoài.
- **Vị trí và integrity:** giữ file gốc `conversations_raw.jsonl` ở repo root; sao chép byte-identical tới `data/processed/conversations_raw.jsonl`. SHA-256 cả hai `6163cdaf60eab05dc29359748d839b7faafbd6f8fd78235ed9e5c146faf7650d`.
- **Validation:** `results/t14_candidate_validation.json` ghi 60 conversation, 18 dev/42 test, **0 issues**. Xác minh đúng bốn turn theo thứ tự, source qids hợp lệ và không giao dev/test; dev legal source chỉ từ `questions_pool_in_small`, test chỉ từ `questions_test300`; gold khớp source và có trong `data/small/articles.jsonl`; OOS dev/test lần lượt thuộc `oos_cal`/`oos_eval`; follow-up đạt `_passes_followup`; provenance khai báo ChatGPT GPT-6.2 và trạng thái review pending. Metadata nguồn do artifact tự khai báo; không có bằng chứng ngoài để xác minh độc lập lịch sử gọi GPT.
- **Tích hợp:** `src/legalrag/data/conversations.py` chọn topic-switch cùng split; generator local vẫn được giữ. Thêm `src/legalrag/data/conversation_validation.py`, `src/legalrag/data/conversation_review.py`, `scripts/validate_conversations.py`, `scripts/review_conversations.py`, và regression tests trong `tests/backend/test_conversation_validation.py` cùng `tests/backend/test_make_conversations.py`. Chưa sửa candidate content/gold và chưa đánh dấu human-reviewed.
- **Công cụ duyệt:** chạy PowerShell từ repo root trong `vsc_py_env`: `python scripts\review_conversations.py`. Mặc định đọc `data\processed\conversations_raw.jsonl`, lưu resume ở `results\conversation_review_progress.json`, và chỉ xuất `data\processed\conversations.jsonl` khi người duyệt chấp nhận đủ 6 dev/14 test. `e` chỉ sửa follow-up, bắt buộc ghi lý do; `d` bắt buộc ghi lý do; `a/s/q` lần lượt chấp nhận/bỏ qua/lưu và thoát. Candidate gốc không bị sửa; file progress khóa theo SHA-256 input.
- **Kiểm thử:** `python tasks.py lint` PASS (78 Python files formatted); `python tasks.py test` PASS (**78 passed**). Regression tests bao phủ split isolation của generator, external provenance, schema/gold/source, pause/resume, edit/discard reason và export threshold.
- **Integrity:** SHA-256 baseline bảo vệ 71 file (datasets/splits, toàn bộ index, calibration và E1–E3 artifacts) lưu ở `results/t14_protected_hashes_before.json`; kết quả đối chiếu sau thay đổi ở `results/t14_protected_hashes_after.json`. Các hash giữ nguyên. Dataset ứng viên là file mới/staged, không thay thế dữ liệu benchmark.
- **Acceptance còn lại:** chưa có người duyệt ứng viên, nên **chưa có** 6 dev/14 test được duyệt và chưa có final conversation dataset. Không chạy LLM, E1–E3, benchmark, recalibration, rebuild index, commit hoặc Ngày 5. Dừng chờ chủ đồ án.

## 10. T14 đóng băng và nghiệm thu giao diện bằng fixture

- Trạng thái “human review: PENDING” trong §9 là ghi nhận lịch sử trước khi chủ đồ án hoàn tất duyệt. Final hiện đã được đối chiếu với progress và candidate; hash, counts, split, review metadata và kết quả protected-file comparison được ghi trong `results/t14_final_dataset_freeze.json` và `results/day4_acceptance/ui_refinement/integrity-after.json`. Candidate gốc không bị thay đổi.
- Provenance candidate khai báo GPT-6.2; không có bằng chứng độc lập về lịch sử gọi dịch vụ. Trong lượt này không gọi LLM local/API. Review-only normalization xác nhận nội dung/gold của final khớp candidate; không có follow-up edit/discard.
- UI được cập nhật theo quyết định bo góc, ChatGPT-inspired nhưng riêng cho trợ lý pháp luật Việt Nam. Thay đổi trực tiếp ở `web/src/styles/app.css` và `web/src/styles/base.css`; web image được build lại. Lint, Vitest, TypeScript check và production build PASS; chi tiết kiểm thử ở `results/day4_acceptance/ui_refinement/verification-summary.json`.
- Browser chỉ dùng fetch fixture cài trước khi reload ứng dụng. Fixture kiểm tra welcome và LLM-down notice, cuộc trò chuyện/citation, source drawer, menu, mode `search`, persistence sau refresh, streaming/stopped state và mobile; không có retrieval thật, API chat thật hoặc LLM. Một lần mở trang trước khi cài interception chỉ gọi GET config/conversations/health; không có POST search/chat. Mobile viewport được đo trước screenshot, không có horizontal overflow. Evidence: `results/day4_acceptance/ui_refinement/browser-fixture-evidence.json` và các ảnh trong cùng thư mục.
- SHA-256 của toàn bộ protected-file baseline khớp; số file và manifest hash được giữ trong `integrity-after.json`. Không đổi corpus, chunks/index, calibration, predictions, E1–E3 hoặc các protected dataset.
- **Acceptance:** T14 final freeze PASS; UI fixture acceptance PASS; Python/frontend checks PASS. **Ngày 4 chưa hoàn tất**: yêu cầu chủ đồ án thử tay theo cổng Ngày 4 vẫn PENDING. Fixture screenshots không thay thế real retrieval acceptance. Không chạy benchmark, LLM, E1–E3, `--final`, không commit và không bắt đầu Ngày 5.

## 11. UI bugfix và repository audit (fixture-only)

### D1. Bugfix summary

| ID | Root cause và thay đổi | Files / regression tests | Kết quả |
|---|---|---|---|
| UI-BUG-01 | New chat được tạo trước khi có câu hỏi hợp lệ. Chuyển sang lazy creation; revision guard ngăn SSE `meta` đến muộn đổi lựa chọn hội thoại. | `web/src/App.tsx`, `web/src/state/chatStore.ts`, `web/src/hooks/chatStream.ts`, `web/src/components/Composer.tsx`; `web/src/App.test.tsx`. | **PASS** — 10 lần bấm New chat và draft chưa gửi tạo 0 request; lần gửi hợp lệ có đúng 1 POST `/api/chat`, không có POST tạo trùng. |
| UI-CLEAN-01 | History summary không có số message nên UI không phân biệt hội thoại rỗng với hội thoại chỉ có user message/đang stream. Thêm `message_count`; chỉ ẩn giá trị đúng bằng 0, giữ lại record thiếu trường để tương thích cũ. | `src/legalrag/api/repository.py`, `web/src/components/ConversationSidebar.tsx`; backend API tests và `web/src/App.test.tsx`. | **PASS** — fixture ẩn hội thoại rỗng, vẫn hiện user-only; không xóa record thật. |
| UI-BUG-02 | Không tìm thấy điều kiện JSX dạng `length &&` trong các component đã kiểm tra. Số 0 hợp lệ ở timing nhưng nhãn nội bộ/raw làm hiển thị khó hiểu. Giữ giá trị 0, trình bày bằng nhãn tiếng Việt; không suppress số liệu thật. | `web/src/components/MessageList.tsx`, `web/src/i18n/vi.ts`, `web/src/components/MessageList.test.tsx`. | **PASS** — fixture không còn số 0 đứng riêng; timing 0 vẫn được biểu diễn có nghĩa. |
| UI-BUG-03 | `trace_json` chưa lưu notice, response mode/reason và trạng thái hoàn tất/ngắt; history hydration vì vậy mất metadata sau refresh/đổi hội thoại. Bổ sung metadata vào JSON hiện có, không đổi schema hoặc dữ liệu DB. | `src/legalrag/api/main.py`, `src/legalrag/api/repository.py`, `web/src/api/types.ts`, `web/src/state/chatStore.ts`, `web/src/hooks/chatStream.ts`, `web/src/App.tsx`, `web/src/components/MessageList.tsx`; API/App/MessageList tests. | **PASS** — A→B→A và refresh khôi phục notice, sources, fallback mode và timings trong fixture. |
| UI-BUG-04 | Desktop sidebar không có trạng thái thu gọn/mở lại rõ ràng. Thêm điều khiển desktop riêng, giữ draft khi đổi layout và không thay đổi overlay mobile. | `web/src/App.tsx`, `web/src/styles/app.css`, `web/src/App.test.tsx`. | **PASS** — draft được giữ; trạng thái desktop 1366/1920 và mobile 390 được đo; không có horizontal overflow. |
| UI-UX-01 | Timing hiện ra với nhãn thô/khó hiểu. Dùng nhãn tiếng Việt nhưng chỉ hiển thị số backend cung cấp. | `web/src/components/MessageList.tsx`, `web/src/i18n/vi.ts`, `web/src/components/MessageList.test.tsx`. | **PASS** với fixture; không suy diễn hoặc tạo timing. |
| UI-UX-02 | Header hiển thị corpus label nội bộ. Bỏ label khỏi UI, giữ nguyên snapshot year và API config. | `web/src/App.tsx`, `web/src/App.test.tsx`. | **PASS** — fixture không có Small/Tiny label; snapshot year vẫn hiển thị. |

### D2. Verification

- Python: `python tasks.py lint` **PASS**; `python tasks.py test` **80 passed** (baseline trước bugfix: 78).
- Frontend trong Docker: lint, TypeScript check, production build **PASS**; Vitest **26 passed / 7 files**. Build web image thành công để chạy fixture trên port 3001.
- Browser fixture: toàn bộ API được mock; 0 real retrieval/search/LLM. Kiểm tra New chat, draft, send-once, stop/truncated state, history, rename/delete fixture, mode selector, metadata restore, source drawer, desktop collapse/reopen, mobile overlay/no-overflow. Final fixture reload ghi nhận 0 page/console errors trong `results/day4_acceptance/ui_refinement/browser-fixture-evidence.json`.
- Evidence của lượt này: `results/day4_acceptance/ui_bugfix/acceptance.json`; ảnh desktop 1366×900 và mobile 390×844 nằm trong `results/day4_acceptance/ui_bugfix/`. Ảnh `desktop-sidebar-collapsed-stable.png` là bằng chứng desktop chính; các ảnh sidebar desktop trước đó là intermediate, không dùng làm acceptance chính.
- Integrity: tính lại SHA-256 các 76 protected files từ baseline `results/day4_acceptance/ui_refinement/integrity-before.json`; **76/76 khớp, 0 missing/changed**. T14, corpus/chunks/index, calibration, saved predictions và E1–E3 không đổi.
- `git diff --check` được chạy lại sau khi cập nhật báo cáo; kết quả **PASS**. Git line-ending warnings hiện có không phải whitespace errors.

### D3. Database safety

- Không đổi schema, không chạy migration, không ghi vào database thật. Chỉ truy vấn aggregate SQLite `mode=ro`: 31 conversations, 25 có message, 6 rỗng; không đọc nội dung message.
- DELETE/rename trên browser chỉ đi vào fixture mock. Không xóa hội thoại thật, volume, cache hoặc record nào.
- Chỉ dừng container web fixture do lượt này khởi chạy ở port 3001. API và web ở port 8000/3000 vốn đã chạy trước lượt này nên được giữ nguyên; LLM vẫn exited.

### D4. Repository audit (read-only)

**Inventory snapshot sau khi thêm evidence:** 18 modified tracked files, 0 staged, 162 untracked files (2,297,997 bytes), 209 ignored files. Trong untracked: `results/` 117 files / 1,784,146 bytes; `web/` 33; `tests/` 5; `scripts/` 3; `src/` 2; repo root 2. Không có untracked file riêng lẻ từ 1 MiB trở lên; `web/package-lock.json` lớn nhất (208,734 bytes). Modified tracked files thuộc nhiều giai đoạn, không phải toàn bộ UI bugfix. Worktree đã dirty trước khi bugfix bắt đầu; các file nguồn hỗn hợp không có baseline đủ để gán từng dòng cho một giai đoạn, nên không suy đoán.

- **KEEP:** application source, tests, `web/package.json`/lockfile, configuration, docs, T14 validation/freeze/provenance và unique acceptance evidence. `conversations_raw.jsonl`/bản copy, progress và freeze được scripts/docs/results tham chiếu; frozen data vẫn theo repository policy, không tự stage.
- **ARCHIVE proposal:** historical diagnostic/failure logs và screenshot intermediate đã nằm trong `results/day4_acceptance/`; đề xuất giữ cấu trúc theo phase hiện có, chỉ nhóm lại sau khi cập nhật mọi path references. Không di chuyển trong lượt này; không xóa lịch sử lỗi hoặc evidence duy nhất.
- **IGNORE:** 209 ignored files: `models/` 102, `data/` 39, `index/` 26, `results/` 34, `src/` 5, repo root 2, `.vscode/` 1. Gồm model weights, dữ liệu/index/runtime artifacts và cache; không stage/commit. `.gitignore` hiện loại `.env`, `data/`, `models/`, `index/`, `var/`, `.cache/`, `node_modules/`, `__pycache__/`.
- **DELETE CANDIDATE, chỉ chờ duyệt:** `check_split.py` (1 file, 1,733 bytes), là helper phân tích một lần; tìm thấy tham chiếu trong preflight status log nhưng không thấy call/reference từ source, scripts, docs, tests, config hay integrity manifest. Ba bản sao log có SHA-256 trùng khớp từng cặp: `results/day4_acceptance/archive/index-fingerprint-smoke-startup.log`/`results/day4_acceptance/archive/real-smoke-startup.log`, `results/day4_acceptance/archive/nginx-fallback-body.log`/`results/day4_acceptance/archive/nginx-sse-body.log`, `results/day4_acceptance/archive/runtime-health-through-web.log`/`results/day4_acceptance/archive/temporary-web-health.log`. Giữ một bản mỗi cặp có thể tiết kiệm 1,696 bytes; cần chủ đồ án chọn tên canonical trước. Không xóa trong lượt này.
- **REVIEW:** provenance của một số root-level/intermediate scripts và một số dòng trong docs/evidence bị trộn qua nhiều task; `results/day4_acceptance/ui_bugfix/desktop-sidebar-collapsed.png` là screenshot intermediate 1708×1125, không dùng làm bằng chứng chính. `scripts/prepare_day4_scope.py` được regression test tham chiếu; review tool, candidate và progress được plan/scripts/freeze tham chiếu. Không đề xuất xóa các file này.
- **Dependencies:** có hai frontend manifests mới (`web/package.json`, `web/package-lock.json`); không thêm Python dependency. Không thể chia chính xác phần UI refinement/bugfix của `web/src/` thành commits độc lập vì source tree được thêm từ giai đoạn trước và không có baseline tracked.

**Cleanup proposal (không thực hiện):** cân nhắc xóa `check_split.py` và một bản trong mỗi cặp log sau khi duyệt; tối đa 3,429 bytes nếu chủ đồ án đồng ý cả bốn mục. Giữ nguyên tất cả historical failures, unique results, protected datasets, screenshots chưa phân loại và files có provenance chưa rõ. Không có archive/move hoặc delete nào được thực hiện.

**Commit grouping proposal (không stage/commit):**

1. Index fingerprint compatibility: `src/legalrag/retrieval/index.py`, `tests/backend/test_index_fingerprint.py`, phần docs tương ứng; không kèm `index/`.
2. Backend API persistence/history: `src/legalrag/api/main.py`, `src/legalrag/api/repository.py`, `tests/backend/test_api_generation.py`, `tests/backend/test_api_http.py`.
3. Frontend T11–T13 và UI bugfix: `docker/web.Dockerfile`, `web/index.html`, `web/package.json`, `web/package-lock.json`, các config trong `web/`, `web/src/**`; phụ thuộc vào API fields của nhóm 2.
4. T14 integration/review: `src/legalrag/data/conversations.py`, `src/legalrag/data/conversation_validation.py`, `src/legalrag/data/conversation_review.py`, `scripts/review_conversations.py`, `scripts/validate_conversations.py`, tests T14; không kèm dataset trong `data/`.
5. Calibration/Phase 0 tooling và docs: `scripts/prepare_day4_scope.py`, `tests/backend/test_prepare_day4_scope.py`, `configs/retrieval.yaml`, docs liên quan. Tách riêng metadata artifacts; cần chủ đồ án duyệt trước khi stage.
6. Docs/evidence summaries: `AGENTS.md`, `plan.md`, `plan_1week.md`, `docs/**`, chỉ thêm các acceptance summaries được duyệt. Không stage `results/` hàng loạt.

## 12. Current status: cleanup and pre-commit verification

This section supersedes earlier pending/proposed status snapshots where they conflict; historical records above are retained.

### Acceptance status

| Area | Current status |
|---|---|
| Python automated checks | **PASS** — lint/format and 80 tests. |
| Frontend automated checks | **PASS** — ESLint, 27 Vitest tests in 7 files, `tsc --noEmit`, and Vite production build. |
| Mocked browser fixture acceptance | **PASS** — prior UI bugfix/refinement fixture evidence; it is not real retrieval or generation. |
| Owner-confirmed UI fixes | **PASS for the two reported fixes only** — boolean normalization prevents numeric-zero JSX output; desktop sidebar-close is hidden while the mobile close control remains; the independent desktop toggle remains. |
| Real retrieval/search fallback | **PASS from the previous authorized runtime acceptance**; not rerun during this cleanup. The fallback is not a generated answer. |
| Real generated-answer/citation acceptance | **PENDING** — no LLM was started; real citation correctness remains unverified. |
| LLM performance diagnostics | **PENDING**. |
| Suggestion verification | **PENDING**. |
| T14 | **FROZEN/COMPLETE** per `results/t14_final_dataset_freeze.json`. |
| Repository cleanup | **COMPLETE** — evidence moves were hash-verified; duplicates/intermediate evidence were retained, not deleted. |
| Owner's Day 4 manual UI walkthrough | **PENDING** — the two reported UI fixes are confirmed, but the full 20-question walkthrough/screenshots are separate acceptance. |
| Day 4 overall | **NOT COMPLETE** — real generated-answer/citation acceptance and the full owner walkthrough remain pending. Day 5 was not started. |

The current frontend source shows `Boolean(...)` normalization in
`web/src/components/MessageList.tsx`, a regression test for numeric persisted
flags in `web/src/components/MessageList.test.tsx`, and the CSS specificity
correction in `web/src/styles/app.css`. The separate desktop toggle remains in
`web/src/App.tsx`. These `web/src/` files are untracked as a tree, so Git has no
tracked baseline from which to isolate an owner-only diff. The backend origin of
numeric flags was not independently verified. The owner confirms both fixes
work; this turn independently reran the frontend checks.

### Cleanup and integrity

- Baseline: branch `main` was ahead 5; 18 modified tracked files, 0 staged, 162 untracked files, 248 ignored files, and 91 evidence files directly under `results/day4_acceptance/`. The detailed snapshot is retained locally at `results/day4_acceptance/verification/pre-cleanup-inventory.json` and is not included in the checkpoint.
- After cleanup: 18 modified tracked files, 0 staged, 149 untracked files, 270 ignored files; the evidence root has only `README.md` and the two deferred SSE fixture files directly in it.
- Moved 89 evidence files into the requested categories. All 89 SHA-256 values match their pre-move values. Three byte-identical duplicate pairs and the intermediate screenshots/logs are retained under `archive/`; no files were deleted. The detailed path mapping is retained locally at `results/day4_acceptance/verification/evidence-path-mapping.json` and is not included in the checkpoint.
- `compose-sse-test.yml` and `nginx-sse-test.conf` remain at the evidence root. Compose parses the file, but its bind source resolves to the nonexistent nested path `results/day4_acceptance/results/day4_acceptance/nginx-sse-test.conf`; the executable fixture was not changed or started. `check_split.py` remains unchanged at the repository root as a deferred cleanup candidate.
- `.gitignore` now narrowly ignores root `conversations_raw.jsonl` and `results/day4_acceptance/archive/`. The candidate and archived evidence remain on disk; `results/conversation_review_progress.json` is still not ignored. The existing `test.py` rule was not changed.
- Of 50 evidence-path references checked in the three updated documents, all 49 intended evidence targets resolve; the remaining reference is the deliberately documented missing SSE Compose bind target. No stale old root paths were found. The 76 protected files remain 76/76 unchanged; T14 candidate/final hashes match the freeze record. Calibration artifacts remain equal at SHA-256 `853e0a4b5b8dcf0ddcfd0f0599c48e42b00e0b65ffe28dd8755005ef1eb2ac3a`.
- Runtime reproduction requires the locally supplied datasets, index artifacts, model weights, and calibration artifacts; these are intentionally not included in Git. A fresh Git clone alone is therefore insufficient to reproduce the current runtime.
- The test-only SSE Compose bind-path issue is deferred technical debt: its configuration was not changed or started.

### Verification run for this cleanup

- `python tasks.py lint`: **PASS**; Ruff checks passed and 78 files were already formatted.
- `python tasks.py test`: **PASS**, 80 passed in 15.08s.
- `docker compose build --no-cache --progress plain web`: **PASS**; ESLint, 27/27 Vitest tests in 7/7 files, `tsc --noEmit`, and Vite production build passed.
- `docker compose config --quiet`: **PASS**. The test-only SSE Compose file is syntactically valid but has the unresolved bind-source issue above.
- Raw outputs and the machine-readable result are in `results/day4_acceptance/verification/validation-summary.json`; per-command logs are beside it. No API/web runtime service, LLM, retrieval, reranking, benchmark, database migration, or volume cleanup was run.

### Owner-approved six-group commit allowlist

1. **Phase 0 and calibration compatibility tooling:** `scripts/prepare_day4_scope.py`, `tests/backend/test_prepare_day4_scope.py`, `configs/retrieval.yaml`, `results/splits.json`.
2. **Index fingerprint compatibility:** `src/legalrag/retrieval/index.py`, `tests/backend/test_index_fingerprint.py`.
3. **Backend API persistence/history metadata:** `src/legalrag/api/main.py`, `src/legalrag/api/repository.py`, `tests/backend/test_api_generation.py`, `tests/backend/test_api_http.py`.
4. **Frontend T11–T13, refinements, and owner fixes:** `docker/web.Dockerfile`, `web/index.html`, `web/eslint.config.js`, `web/package.json`, `web/package-lock.json`, `web/tsconfig.json`, `web/vite.config.ts`, `web/vitest.config.ts`; `web/src/App.tsx`, `web/src/App.test.tsx`, `web/src/main.tsx`, `web/src/api/client.ts`, `web/src/api/sse.ts`, `web/src/api/sse.test.ts`, `web/src/api/types.ts`, `web/src/components/Composer.tsx`, `web/src/components/Composer.test.tsx`, `web/src/components/ConversationSidebar.tsx`, `web/src/components/ConversationSidebar.test.tsx`, `web/src/components/MarkdownAnswer.tsx`, `web/src/components/MarkdownAnswer.test.tsx`, `web/src/components/MessageList.tsx`, `web/src/components/MessageList.test.tsx`, `web/src/components/SourcesDrawer.tsx`, `web/src/components/WelcomeScreen.tsx`, `web/src/hooks/chatStream.ts`, `web/src/hooks/useAutoScroll.ts`, `web/src/i18n/vi.ts`, `web/src/state/chatStore.ts`, `web/src/styles/app.css`, `web/src/styles/base.css`, `web/src/styles/tokens.css`, `web/src/test/setup.ts`, `web/src/utils/citations.ts`, `web/src/utils/citations.test.ts`. Keep this as one group unless the owner approves partial staging; the whole source tree is untracked and has no clean tracked baseline.
5. **T14 integration, validation, and review tooling:** `src/legalrag/data/conversations.py`, `src/legalrag/data/conversation_validation.py`, `src/legalrag/data/conversation_review.py`, `scripts/review_conversations.py`, `scripts/validate_conversations.py`, `tests/backend/test_make_conversations.py`, `tests/backend/test_conversation_validation.py`.
6. **Documentation and approved compact evidence summaries:** `.gitignore`, `AGENTS.md`, `plan.md`, `plan_1week.md`, `docs/annotation_guideline.md`, `docs/data_card.md`, `docs/day4_report.md`, `docs/decisions.md`, `docs/experiment_log.md`, `results/t14_candidate_validation.json`, `results/t14_final_dataset_freeze.json`, `results/day4_acceptance/README.md`, `results/day4_acceptance/verification/validation-summary.json`.

Mixed-purpose paths that may need partial staging or must stay whole include
`.gitignore` (the pre-existing `test.py` rule plus the new narrow rules),
`configs/retrieval.yaml`, `results/splits.json`, `tests/backend/test_make_conversations.py`,
`src/legalrag/api/main.py`, the entire untracked `web/src/` tree, and the
cross-phase docs/plans. Do not include raw/large results, `data/`, `models/`,
`index/`, calibration or prediction artifacts, the local conversation progress,
or either candidate dataset in commits. The compact reports above are permitted;
raw logs, detailed inventory snapshots/path maps, archived evidence, and local
review progress remain local.

Theo `AGENTS.md`, không commit `data/`, `models/`, `index/`, `.cache/`, `var/`, `.env`, secrets/tokens hoặc large results. `conversations_raw.jsonl` tại repo root, calibration outputs, progress/freeze evidence và các acceptance logs cần chủ đồ án xác nhận trước khi stage. Không dùng `git add .`; không stage/commit trong lượt này.

### D5. Remaining blockers

- Real LLM CPU performance diagnostics, real generated-answer acceptance, and citation correctness with a real LLM remain **PENDING**.
- Suggestion verification remains **PENDING**; browser fixtures do not substitute for this check.
- Repository cleanup is **COMPLETE**; the test-only SSE Compose bind-path issue remains deferred technical debt and was not fixed or started.
- The full owner Day 4 walkthrough with 20 questions/screenshots remains **PENDING**. Day 4 is **NOT COMPLETE**; Day 5 has not started.
