# Báo cáo Ngày 4 — T10 đến T14

## Kết luận

Chưa hoàn thành toàn bộ Ngày 4. T10 đã có triển khai backend và kiểm thử phần lớn logic cục bộ; T14 đã có mã chuẩn bị và test giả. T11–T13 và các acceptance tích hợp/LLM thật còn **PENDING**. Không bắt đầu Ngày 5.

## 1. Tiến độ theo task

| Task | Trạng thái | Bằng chứng / giới hạn |
|---|---|---|
| T10 API | **PENDING** tổng thể | Có CRUD, health/config/search/chat SSE, SQLite WAL, calibration guard, LLM-down fallback. `python tasks.py test` — 50 passed; `python tasks.py lint` — pass; `docker compose config --quiet` — pass. Còn acceptance Docker/nginx, volume permission/restart, queue, timeout, cancellation chưa được chạy. |
| T11 nền web/design | **PENDING** | Repo chưa có React/Vite app/package manifest. Cache npm không có fontsource, Vitest, Zustand, react-markdown/remark-gfm. Không tải package ngoài hoặc đổi framework. |
| T12 UI chat | **PENDING** | Chưa có frontend; chưa có demo Docker hoặc Vitest. |
| T13 sidebar | **PENDING** | Chưa có frontend; CRUD API đã có nhưng chưa kiểm tra từ giao diện. |
| T14 generator | **PENDING** execution | Generator, prompt, `--resume`, provenance và fake-client tests đã có. Không bật LLM thật; không tạo `conversations_raw.jsonl`. |

## 2. Acceptance T10–T14

| Acceptance | Trạng thái | Lệnh / bằng chứng |
|---|---|---|
| API health, config và CRUD | **PASS** unit/API tests | `python tasks.py test`; config metadata và CRUD được test qua `TestClient`. |
| SSE event order và LLM-down fallback | **PASS** với fake retriever | `tests/backend/test_api_routes.py`; đã xác minh meta → status → sources → notice → final cùng lưu hai messages. Chưa phải kiểm tra nginx. |
| SQLite WAL ghi/đọc đồng thời | **PASS** trên SQLite tạm của test | `tests/backend/test_api_persistence.py`; 32 ghi đồng thời, đọc song song và xác nhận `journal_mode=wal`. Named volume chưa được kiểm tra. |
| Calibration hash mismatch | **PASS** unit test | `tests/backend/test_api_calibration.py`; hash cũ gây lỗi rõ ràng. |
| Đầu vào rỗng/quá dài | **PASS** API test | `tests/backend/test_api_routes.py`; trả 422. |
| Generation queue/timeout/cancel và lưu `truncated` | **PENDING** | Chưa có kiểm thử tích hợp cho các nhánh này. |
| `docker compose config` | **PASS** | `docker compose config --quiet`. |
| Chạy container API/web, API health qua nginx | **PENDING** | Không build/start vì base image `python:3.11-slim` và `nginx:alpine` không có tag trong local image cache; không kéo image từ Internet. |
| Named-volume quyền ghi và persistence qua restart | **PENDING** | Chưa khởi động API container; không xóa hoặc tạo lại volume. |
| `scripts/sse_check.py` qua web/nginx | **PENDING** | Chưa chạy vì web/API đang dừng; script chạy search thật và cần index runtime. |
| Frontend build/lint/Vitest và UI acceptance | **PENDING** | Thiếu dependency offline; chưa có app frontend để build/test. |
| T14 fake-client test | **PASS** | Nằm trong `python tasks.py test`; kiểm tra lọc và resume trong thư mục tạm. |
| T14 sinh 60 ứng viên local | **PENDING** | Không khởi động LLM thật; ngưỡng tốc độ tối thiểu chưa được xác minh. |

## 3. API và SSE

Đã triển khai các route:

- `GET /api/health`, `GET /api/config`
- `GET/POST /api/conversations`, `GET/PATCH/DELETE /api/conversations/{id}`
- `POST /api/search`
- `POST /api/chat`

Chat SSE phát `meta`, `status`, `sources`, `token`, `notice`, `final`, `error`; ping định kỳ 15 giây. Có semaphore mặc định một generation, trạng thái queued, giới hạn thời gian generation 120 giây, lưu phần đã sinh khi client hủy, và fallback search khi LLM không sẵn sàng. Fallback được test bằng giả lập; timeout/cancel và streaming generation chưa được nghiệm thu. Search timing tách retrieval/rerank qua `Retriever.search_with_timings`; chữ ký `Retriever.search` giữ nguyên.

## 4. Frontend và suggestion candidates

- T11–T13 chưa có component, parser SSE, Markdown renderer, Composer, citation UI hay sidebar.
- Compose hiện có proxy `/api/` với `proxy_buffering off`; chưa chạy qua nginx.
- [suggestion_candidates.md](./suggestion_candidates.md) có tám câu lấy từ pool đủ điều kiện, không chứa từ “phạt”, đa dạng loại văn bản. Top-4 được dùng tạm trong `/api/config`. Top-3 retrieval, citation correctness và hallucination status đều **PENDING**; chưa gọi chúng là đã đạt acceptance.

## 5. T14

- **Code:** có generator, JSONL output, prompt few-shot, lọc câu nối tiếp, provenance model/GGUF, resume theo candidate ID và chống trùng follow-up.
- **Test:** fake client trong test ghi vào thư mục tạm, không ghi vào artifact thực nghiệm.
- **Execution:** **PENDING**; số ứng viên thực tế = 0, tỷ lệ qua filter chưa có. Không dùng model khác hoặc dịch vụ API ngoài.

## 6. Kiểm thử, dữ liệu và cấu hình

- Baseline trước Ngày 4 theo hồ sơ hiện có: 43 tests. Sau thay đổi: 50 tests passed; thêm 7 test.
- `python tasks.py lint`: pass sau khi format. `docker compose config --quiet`: pass.
- Không chạy frontend build, Docker integration, benchmark, `--final`, retrieval/rerank experiment, hay LLM thật.
- Không sửa `docker-compose.yml`; mappings hiện có giữ web `127.0.0.1:${WEB_PORT:-3000}`, LLM `127.0.0.1:8080`, API không publish, SQLite/cache dùng named volumes `app_var`/`app_cache`.
- Hash hiện tại đối chiếu `results/splits.json`:

| Dữ liệu | Kết quả |
|---|---|
| dev | MATCH — `5a31e5b6dcbbf95af48e9c121417e0d85dc1bd02ffd6e1348cf448d006a7ac84` |
| test300 | MATCH — `8c2c131a6e1db81731fcbf87621a31dd60a633697c9537f3294d32733432a2d9` |
| pool | MATCH — `87bb78ba3191eaa0523367e6eb8aa0218d3d9de33a4e974c572ca35e22bf928e` |
| OOS | MATCH — `1036d738e709055986a8eea1881012a7f307b0c2830fbe189270da6fe23f0bec` |
| small articles | MATCH — `556d122032f59b5aa3d56a0dfb4dc821352ab40085c93bf79cb93966398e4cbf` |

Không thay dev, test300, pool, OOS, corpus, E3 hay calibration artifacts.

## 7. Files thay đổi trong phần Ngày 4 này

- Backend: `src/legalrag/api/main.py`, `src/legalrag/api/db.py`, `src/legalrag/api/repository.py`, `src/legalrag/retrieval/retriever.py`, `src/legalrag/cli.py`.
- T14: `src/legalrag/data/conversations.py`, `prompts/gen_followup_vi.txt`, `docs/annotation_guideline.md`.
- Web acceptance support: `scripts/sse_check.py`, `docs/suggestion_candidates.md`, `configs/default.yaml`.
- Tests: `tests/backend/test_api_config.py`, `test_api_calibration.py`, `test_api_persistence.py`, `test_api_routes.py`, `test_make_conversations.py`.
- Logs: `docs/experiment_log.md`, `docs/decisions.md`, `docs/day4_report.md`.
- Không chỉnh Compose; không thêm dependency hoặc tải model.

Worktree đã có các thay đổi từ trước khi bắt đầu, gồm `AGENTS.md`, `configs/retrieval.yaml`, `results/splits.json`, các artifacts Phase 0 và một số file khác. Những thay đổi đó được giữ nguyên và không được tính là thay đổi do task này.

## 8. Container, blockers và bước tiếp theo

- Khi bắt đầu, API, web và llm-cpu đều `Exited (0)`; không khởi động LLM hoặc benchmark. Sau các lệnh test, chỉ có các container tools tạm thời được chạy và tự kết thúc. Trạng thái cuối cần xác nhận bằng `docker compose ps --all`.
- Blocker chính: dependency frontend chưa có trong cache và base images Docker cần thiết không được cache dưới tên tag; project policy không cho tải những thứ này ngoài bước download-models.
- Để tiếp tục acceptance còn thiếu: cung cấp packages frontend/base images từ nguồn nội bộ được phép; sau đó build web/API, test volume permissions/persistence, chạy health/CRUD qua web, test timeout/cancellation/queued với LLM giả, và chạy `scripts/sse_check.py` khi có index test nhỏ.
- Chỉ chạy suggestion acceptance và T14 real generation sau khi chủ đồ án cho phép khởi động Qwen2.5-3B và điều kiện máy đủ tài nguyên/đạt tối thiểu 2 token/s đã được xác nhận.
- Không cần quyết định đổi model, rerank, τ hoặc corpus; các cấu hình thực nghiệm này được giữ nguyên. **Dừng tại cuối Ngày 4; chưa bắt đầu Ngày 5.**
