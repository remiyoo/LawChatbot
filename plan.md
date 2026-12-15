# plan.md: kế hoạch triển khai cho agent

Đồ án: **Trợ lý hỏi đáp pháp luật tiếng Việt** (RAG hội thoại nhiều lượt), có giao diện chat tương tự DeepSeek, chạy bằng Docker.

> Tài liệu này là nguồn sự thật duy nhất cho agent. Đọc hết §0 đến §3 trước khi viết code. Khi plan và thực tế mâu thuẫn, ghi lại trong `docs/decisions.md` rồi cập nhật plan, không âm thầm làm khác.

Mục lục: §0 Quy ước · §1 Tổng quan và quyết định · §2 Kiến trúc · §3 Cấu trúc repo · §4 Docker · §5 Cấu hình · §6 Hợp đồng dữ liệu · §7 API · §8 Tính năng · §9 Đặc tả UI · §10 Danh sách task · §11 Kiểm thử và cắt phạm vi

---

## 0. Quy ước làm việc cho agent

1. **Thứ tự:** làm task theo ID trong §10. Mỗi task có mức ưu tiên (P0 bắt buộc, P1 nên có, P2 tùy chọn) và danh sách *Acceptance*. Chưa đạt Acceptance thì không sang task phụ thuộc.
2. **Sau mỗi task:** chạy `make lint` và `make test`, ghi số liệu mới vào `docs/experiment_log.md` (nếu có), tick các ô `- [ ]` của task trong file này, commit với message dạng `T07: add RRF hybrid retrieval`.
3. **Không đoán.** Mọi điểm đánh dấu **CẦN XÁC MINH** (cấu trúc file dữ liệu, tên model và file GGUF, tag Docker image, tên package, tên tham số CLI) phải được kiểm tra bằng lệnh, `--help` hoặc tài liệu chính thức, rồi ghi ngày, nguồn và kết luận vào `docs/decisions.md`.
4. **Không commit:** `data/` (trừ `data/sample`, `data/tiny`), `models/`, `index/`, `.cache/`, `var/`, `.env`, `results/runs/` lớn. Không bao giờ commit khóa API.
5. **Không hardcode** đường dẫn, ngưỡng, tên model, cổng. Tất cả đi qua cấu hình (§5) hoặc biến môi trường.
6. **Mọi con số trong báo cáo phải sinh từ `results/`.** Không tự điền, không làm tròn thành số đẹp.
7. **Ngôn ngữ:** mã, tên biến, tên file bằng tiếng Anh; mọi chuỗi giao diện bằng tiếng Việt nằm trong `web/src/i18n/vi.ts`; tài liệu và commit body có thể tiếng Việt.
8. **Nhật ký (log):** không ghi nội dung câu hỏi của người dùng ở mức INFO. Chỉ ghi ID, độ dài, thời gian từng bước. Nội dung chỉ xuất hiện ở mức DEBUG và mặc định tắt.
9. **Tái lập:** seed cố định (`seed: 42`), `temperature: 0` khi đánh giá, ghim phiên bản thư viện sau khi cài thành công (`pip freeze > requirements/lock.txt`, `package-lock.json`).
10. **Cắt phạm vi:** nếu trễ, cắt theo thứ tự ở §11.3, từ P2 trở lên. Không cắt P0.

---

## 1. Tổng quan và quyết định đã chốt

**Mục tiêu.** Xây chatbot hỏi đáp văn bản pháp luật tiếng Việt: truy hồi điều luật liên quan, sinh câu trả lời có trích dẫn bằng model nhỏ chạy cục bộ, từ chối khi không có căn cứ, hiểu câu hỏi nối tiếp nhiều lượt, và có giao diện web dùng được thật.

**Câu hỏi nghiên cứu**
- RQ1: hybrid search, reranking và chunking theo Điều/Khoản cải thiện truy hồi bao nhiêu so với BM25 hoặc dense thuần?
- RQ2: model 1.5B đến 3B có trả lời bám nguồn, trích dẫn đúng và từ chối đúng không?
- RQ3: viết lại câu hỏi bằng model nhỏ có đủ tốt cho câu nối tiếp, so với không dùng lịch sử, nối nguyên lịch sử và model lớn (mốc cận trên)?

### 1.1 Bảng quyết định

| Hạng mục | Quyết định |
|---|---|
| Backend | Python 3.11, FastAPI, uvicorn, `sse-starlette`, pydantic v2, SQLite (stdlib `sqlite3`, chế độ WAL) |
| Frontend | React 18, Vite, TypeScript, Zustand, `react-markdown` + `remark-gfm`, `lucide-react`, `@fontsource-variable/dm-sans`, `@fontsource-variable/montserrat`, CSS thuần với biến (không Tailwind), Vitest + Testing Library |
| LLM | Server tương thích OpenAI API: `llama-server` (llama.cpp) hoặc Ollama. Model Qwen2.5-1.5B/3B-Instruct GGUF Q4_K_M. Gemini chỉ dùng cho judge và mốc cận trên khi đánh giá |
| Retrieval | `bm25s` (thay thế: `rank_bm25`), `faiss-cpu` (IndexFlatIP, vector đã chuẩn hóa), `sentence-transformers` cho embedding (`multilingual-e5-small`) và reranker (`bge-reranker-v2-m3`), tách từ `pyvi` |
| Dữ liệu | `GreenNode/zalo-ai-legal-text-retrieval-vn` (MTEB/BEIR, bản chụp năm 2021): 61.425 điều luật, 3.196 câu hỏi có nhãn; dự phòng `nntoan209/ZaloLegal` |
| Docker | Docker Compose, profile theo phần cứng: `cpu`, `nvidia`, `rocm`, `vulkan`, `external` |
| Chạy trên Kaggle | Không dùng Docker; cài bằng `requirements/gpu.txt` và dùng cùng CLI (§4.9) |

### 1.2 Thay đổi so với kế hoạch trước (plan mới ghi đè)

1. Gradio bị thay bằng **web React + FastAPI**. Mục 8 cũ (`app/gradio_app.py`) không còn dùng.
2. **Cách trích dẫn đổi sang số thứ tự `[n]`** (n là số nguồn trong prompt) thay cho `[Điều x, luật y]`. Giao diện biến `[n]` thành chip bấm được. Chuỗi hiển thị trên chip vẫn là "Điều x".
3. `llm_client.py` chỉ có **một client kiểu OpenAI-compatible** (cộng một backend Gemini riêng cho đánh giá). Không còn backend riêng cho Ollama, llama.cpp.
4. Một CLI thống nhất: `python -m legalrag.cli <lệnh>`. Makefile chỉ bọc lệnh `docker compose`.
5. Pipeline là **generator phát sự kiện**; API, CLI và code đánh giá đều dùng chung pipeline đó để số liệu đánh giá phản ánh đúng thứ chạy ở demo.

### 1.3 Ngoài phạm vi

Đăng nhập nhiều người dùng, chế độ tối, fine-tune model, ứng dụng di động, tư vấn pháp lý. Giao diện luôn có cảnh báo "chỉ để tham khảo".

### 1.4 Quyết định về dữ liệu cũ (đã chốt với chủ đồ án)

Dữ liệu là bản chụp năm 2021 (văn bản mới nhất trong corpus ban hành năm 2021). Nhiều nhãn trỏ tới văn bản đã được sửa đổi, thay thế hoặc hết hiệu lực (ví dụ Nghị định 100/2019/NĐ-CP về xử phạt giao thông, theo các nguồn tin đã hết hiệu lực từ 15/5/2026). **Chấp nhận dùng dữ liệu cũ vì chưa có bộ dữ liệu mới; đồ án đánh giá kỹ thuật trên dữ liệu cũ, không cố cập nhật luật.** Hệ quả bắt buộc:

- Kết quả truy hồi chỉ có nghĩa là "tìm đúng điều luật mà bộ dữ liệu gán nhãn", không phải "đúng với luật hôm nay".
- Giao diện, README và báo cáo luôn ghi rõ dữ liệu đến hết năm 2021 (F14). Không có chức năng nào được mô tả là cho biết luật còn hiệu lực.
- Khoảng 20% câu hỏi (669/3.298 dòng) chứa "phạt"; nhiều câu trong số này thuộc nhóm đã bị thay thế. Gắn cờ nhóm này trong dữ liệu đánh giá để báo cáo riêng, và không đưa câu hỏi về mức phạt vào gợi ý ở màn hình chào.
- Không dùng ngưỡng cảnh báo theo năm cho từng văn bản (mọi văn bản đều từ 2021 trở về trước); chỉ hiển thị năm ban hành như thông tin.

---

## 2. Kiến trúc

```
Trình duyệt ──HTTP──▶ web (nginx: tĩnh + proxy /api, tắt buffer cho SSE)
                          │
                          ▼
                     api (FastAPI) ──▶ SQLite  var/app.db   (hội thoại, tin nhắn, phản hồi)
                          │  │
                          │  └────────▶ index/ + data/        (BM25, FAISS, chunk meta)
                          │  └────────▶ embedding + reranker  (sentence-transformers, trong tiến trình)
                          ▼
                     llm (llama-server, OpenAI-compatible, cổng 8080)
```

**Luồng một lượt chat** (chế độ `qa`):

```
POST /api/chat
 → nạp hội thoại từ DB, dựng Session
 → Pipeline.respond() phát sự kiện:
     status(analyze) → route → status(retrieve) → status(rerank) → sources
     → status(generate) → token... → final
 → lưu tin nhắn, cập nhật tóm tắt và các điều đã trích → SSE đóng
```

**Chế độ `search`** (chỉ tìm điều luật) bỏ qua bước sinh: phát `sources` rồi `final`.

**Nguyên tắc kiến trúc**
- `legalrag.chat.pipeline` không biết gì về HTTP. API chỉ chuyển sự kiện thành SSE.
- Các tác vụ nặng (embedding, rerank) chạy trong threadpool (`run_in_threadpool`) để không chặn event loop.
- Có tối đa `MAX_CONCURRENT_GENERATIONS` lượt sinh cùng lúc (mặc định 1 trên CPU); lượt thứ hai nhận sự kiện `status(queued)`.
- Server LLM không sẵn sàng thì tự hạ xuống chế độ `search` kèm sự kiện `notice` (§8 F13).

---

## 3. Cấu trúc repo

```
legal-rag-chat/
├── plan.md                          # tài liệu này
├── README.md                        # cài đặt, lệnh chạy, kết quả chính, cảnh báo pháp lý
├── Makefile                         # alias docker compose: up, down, build, models, data, index, eval-*, test, lint
├── docker-compose.yml               # web, api, tools, llm-cpu|nvidia|rocm|vulkan (theo profile)
├── docker-compose.dev.yml           # ghi đè khi phát triển: hot reload api + vite dev server
├── .env.example                     # PROFILE, WEB_PORT, LLM_*, GEMINI_API_KEY (để trống)
├── .gitignore  .dockerignore
├── pyproject.toml                   # package legalrag, cấu hình ruff và pytest
├── docker/
│   ├── api.Dockerfile               # python slim, torch CPU (build arg TORCH_INDEX), non-root
│   ├── web.Dockerfile               # build vite → nginx
│   └── nginx.conf                   # SPA fallback + proxy /api/ (proxy_buffering off)
├── requirements/
│   ├── base.txt                     # pyyaml pydantic numpy typer httpx orjson diskcache tqdm
│   ├── api.txt                      # base + fastapi uvicorn sse-starlette sentence-transformers faiss-cpu bm25s pyvi openai
│   ├── eval.txt                     # api + pandas matplotlib pymupdf google-genai
│   ├── gpu.txt                      # dùng cho Kaggle / máy GPU không Docker
│   └── dev.txt                      # ruff pytest pytest-asyncio
├── configs/
│   ├── default.yaml                 # seed, đường dẫn, tỉ lệ chia, corpus_size, số held-out laws
│   ├── retrieval.yaml               # chunking, embedding, k, rrf_k, rerank, top_n
│   ├── generation.yaml              # llm, token budget, ngưỡng từ chối, chu kỳ tóm tắt, giới hạn options
│   ├── profiles/                    # cpu.yaml kaggle_gpu.yaml local_nvidia.yaml local_amd_linux.yaml local_amd_windows.yaml
│   └── experiments/                 # e01_bm25.yaml … m05_gemini_rewrite.yaml (mỗi file ghi đè tham số gốc)
├── prompts/                         # analyzer_vi.txt answer_vi.txt summarize_vi.txt judge_vi.txt gen_followup_vi.txt
├── data/                            # raw/ interim/ processed/ eval/  (gitignored) · sample/ tiny/ (commit)
├── models/                          # *.gguf (gitignored)
├── index/                           # bm25/, faiss.index, chunk_meta.parquet, calibration.json (gitignored)
├── var/                             # app.db (gitignored)
├── src/legalrag/
│   ├── cli.py                       # typer: data, index, eval-ret, chat-data, eval-gen, eval-conv, benchmark, serve-check
│   ├── config.py                    # nạp YAML, gộp profile + experiment + env, trả dataclass Settings
│   ├── utils/                       # io.py text.py seed.py timing.py device.py
│   ├── data/                        # download.py parse_corpus.py subset.py split.py chunking.py make_conversations.py
│   ├── retrieval/                   # bm25.py dense.py hybrid.py reranker.py index.py retriever.py
│   ├── generation/                  # llm_client.py cache.py prompts.py answer.py citation.py
│   ├── chat/                        # session.py memory.py analyzer.py pipeline.py events.py
│   ├── api/
│   │   ├── main.py                  # app factory, lifespan nạp index/model, CORS, log
│   │   ├── settings.py              # biến môi trường của API
│   │   ├── deps.py                  # singleton Retriever, Pipeline, Repository
│   │   ├── schemas.py               # pydantic request/response
│   │   ├── sse.py                   # định dạng và ngắt kết nối SSE
│   │   ├── db.py                    # kết nối SQLite, DDL, migration tối giản
│   │   ├── repository.py            # CRUD hội thoại, tin nhắn, phản hồi
│   │   └── routes/                  # chat.py conversations.py search.py system.py feedback.py
│   └── evaluation/                  # retrieval_metrics.py generation_metrics.py conversation_metrics.py judge.py run_experiment.py stats.py report.py
├── web/
│   ├── package.json  vite.config.ts  tsconfig.json  index.html
│   └── src/
│       ├── main.tsx  App.tsx
│       ├── i18n/vi.ts               # toàn bộ chuỗi giao diện
│       ├── api/                     # client.ts sse.ts types.ts
│       ├── state/                   # store.ts (Zustand)
│       ├── hooks/                   # useChatStream.ts useConversations.ts useAutoScroll.ts useMediaQuery.ts
│       ├── components/              # Sidebar ConversationList ChatView MessageList UserMessage AssistantMessage
│       │                            # ProcessPanel CitationChip SourcesDrawer Composer ModeToggle WelcomeScreen
│       │                            # DisclaimerBar SettingsDrawer TraceDrawer Markdown Toast StatusBanner
│       ├── styles/                  # tokens.css base.css components.css
│       └── utils/                   # citations.ts format.ts
├── scripts/                         # download_models.py benchmark_speed.py review_conversations.py serve_llm.sh serve_llm.ps1
├── notebooks/                       # 01_eda.ipynb 02_error_analysis.ipynb kaggle_run.ipynb
├── tests/                           # backend/ (unit, api) · fixtures/ (llm giả, mini corpus)
├── results/                         # runs/<exp_id>/{metrics.json,predictions.jsonl,config.yaml} · tables/ · figures/
├── reports/                         # báo cáo, slide, link video
└── docs/                            # data_card.md annotation_guideline.md experiment_log.md decisions.md hardware_report.md
```

### 3.1 Hợp đồng giữa các module (chữ ký chính)

```python
# retrieval/retriever.py
@dataclass
class Hit:
    chunk_id: str; law_id: str; article_id: str; title: str
    text: str; score: float; rank: int

class Retriever:
    def search(self, query: str, k: int = 20, *, rerank: bool = True,
               top_n: int = 10) -> list[Hit]: ...      # BM25 ‖ dense → RRF → (rerank) → gộp về cấp Điều

# generation/llm_client.py
class LLMClient:
    def chat(self, messages: list[dict], *, json_mode: bool = False, temperature: float = 0.0,
             max_tokens: int = 300, stream: bool = False) -> str | Iterator[str]: ...
    def health(self) -> bool: ...

# generation/answer.py
def build_answer_prompt(question: str, sources: list[Hit], summary: str,
                        recent_turns: list[tuple[str, str]]) -> list[dict]: ...
def extract_citations(text: str, n_sources: int) -> list[int]: ...   # chỉ giữ n hợp lệ

# chat/session.py, analyzer.py, pipeline.py
@dataclass
class Route: type: Literal["phap_ly","chao_hoi","ngoai_pham_vi","lam_ro","meta"]; standalone_q: str | None; clarify_q: str | None

class Session:   # turns, summary, cited (điều đã trích gần nhất)
    ...

class Pipeline:
    def respond(self, session: Session, user_msg: str, *, mode: str = "qa",
                options: Options | None = None) -> Iterator[Event]: ...
# Event: {"type": "status"|"route"|"sources"|"token"|"notice"|"final", ...}  (xem §7.3)
```

---

## 4. Docker

### 4.1 Nguyên tắc

- Mọi thành phần chạy trong container để tránh xung đột thư viện: `web`, `api`, `tools` (cùng image với `api`, dùng cho dữ liệu, index, đánh giá), và một server LLM.
- **Model và dữ liệu không nằm trong image.** Chúng ở volume (`./models`, `./data`, `./index`, cache Hugging Face) để build nhanh và image nhỏ.
- Container chạy bằng người dùng không phải root. Không có bí mật trong image; khóa API chỉ truyền qua biến môi trường.
- Chỉ một dịch vụ LLM chạy tại một thời điểm, chọn bằng **compose profile**. Mọi biến thể đều có bí danh mạng `llm` nên `api` luôn gọi `http://llm:8080/v1`.

### 4.2 `docker-compose.yml` (khung cần hiện thực)

```yaml
name: legal-rag-chat

x-api-env: &api-env
  PROFILE: ${PROFILE:-cpu}
  LLM_BASE_URL: ${LLM_BASE_URL:-http://llm:8080/v1}
  LLM_MODEL: ${LLM_MODEL:-qwen2.5-3b-instruct}
  GEMINI_API_KEY: ${GEMINI_API_KEY:-}
  HF_HOME: /cache/hf
  DB_PATH: /app/var/app.db
  MAX_CONCURRENT_GENERATIONS: ${MAX_CONCURRENT_GENERATIONS:-1}

x-llm-common: &llm-common
  image: ghcr.io/ggml-org/llama.cpp:server          # CẦN XÁC MINH tên image và tag mỗi biến thể
  restart: unless-stopped
  volumes: ["./models:/models:ro"]
  networks: { default: { aliases: [llm] } }
  healthcheck:                                       # nếu image thiếu curl: đổi sang wget hoặc bỏ, api đã có retry
    test: ["CMD", "curl", "-f", "http://localhost:8080/health"]
    interval: 15s
    timeout: 5s
    retries: 10
    start_period: 60s

services:
  web:
    build: { context: ., dockerfile: docker/web.Dockerfile }
    ports: ["${WEB_PORT:-3000}:80"]
    depends_on: [api]
    restart: unless-stopped

  api:
    image: legal-rag-api:local
    build:
      context: .
      dockerfile: docker/api.Dockerfile
      args: { TORCH_INDEX: "${TORCH_INDEX:-https://download.pytorch.org/whl/cpu}" }
    environment: *api-env
    volumes:
      - ./configs:/app/configs:ro
      - ./prompts:/app/prompts:ro
      - ./data:/app/data
      - ./index:/app/index
      - ./var:/app/var
      - ./.cache:/app/.cache
      - hf_cache:/cache/hf
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/api/health"]
      interval: 15s
      timeout: 5s
      retries: 10
      start_period: 90s
    restart: unless-stopped

  tools:                      # docker compose run --rm tools <lệnh cli>
    profiles: ["tools"]
    image: legal-rag-api:local
    entrypoint: ["python", "-m", "legalrag.cli"]
    environment: *api-env
    volumes:
      - ./configs:/app/configs
      - ./prompts:/app/prompts
      - ./data:/app/data
      - ./index:/app/index
      - ./models:/app/models
      - ./results:/app/results
      - ./var:/app/var
      - ./.cache:/app/.cache
      - hf_cache:/cache/hf

  llm-cpu:
    <<: *llm-common
    profiles: ["cpu"]
    command: >
      -m /models/${LLM_GGUF:-qwen2.5-3b-instruct-q4_k_m.gguf} --alias ${LLM_MODEL:-qwen2.5-3b-instruct}
      --host 0.0.0.0 --port 8080 -c ${LLM_CTX:-3072} -t ${LLM_THREADS:-6} -np 1 -ngl 0

  llm-nvidia:
    <<: *llm-common
    image: ghcr.io/ggml-org/llama.cpp:server-cuda    # CẦN XÁC MINH
    profiles: ["nvidia"]
    command: >
      -m /models/${LLM_GGUF:-qwen2.5-3b-instruct-q4_k_m.gguf} --alias ${LLM_MODEL:-qwen2.5-3b-instruct}
      --host 0.0.0.0 --port 8080 -c ${LLM_CTX:-4096} -np 1 -ngl 99
    deploy:
      resources:
        reservations:
          devices: [{ driver: nvidia, count: all, capabilities: [gpu] }]

  llm-vulkan:                  # AMD hoặc Intel trên Linux; thử trước cho RX 9060 XT
    <<: *llm-common
    image: ghcr.io/ggml-org/llama.cpp:server-vulkan  # CẦN XÁC MINH
    profiles: ["vulkan"]
    devices: ["/dev/dri:/dev/dri"]
    group_add: ["video", "render"]
    command: >
      -m /models/${LLM_GGUF:-qwen2.5-3b-instruct-q4_k_m.gguf} --alias ${LLM_MODEL:-qwen2.5-3b-instruct}
      --host 0.0.0.0 --port 8080 -c ${LLM_CTX:-4096} -np 1 -ngl 99

  llm-rocm:                    # AMD Linux (ROCm). RDNA 4 phải kiểm tra image có hỗ trợ gfx1200 không
    <<: *llm-common
    image: ghcr.io/ggml-org/llama.cpp:server-rocm    # CẦN XÁC MINH
    profiles: ["rocm"]
    devices: ["/dev/kfd:/dev/kfd", "/dev/dri:/dev/dri"]
    group_add: ["video", "render"]
    security_opt: ["seccomp=unconfined"]
    command: >
      -m /models/${LLM_GGUF:-qwen2.5-3b-instruct-q4_k_m.gguf} --alias ${LLM_MODEL:-qwen2.5-3b-instruct}
      --host 0.0.0.0 --port 8080 -c ${LLM_CTX:-4096} -np 1 -ngl 99

volumes:
  hf_cache:
```

Profile `external` không có dịch vụ nào: `api` gọi server LLM chạy trên máy chủ (host) qua `LLM_BASE_URL=http://host.docker.internal:8080/v1` (Linux cần thêm `extra_hosts: ["host.docker.internal:host-gateway"]` cho `api`).

### 4.3 `docker/api.Dockerfile`

```dockerfile
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/cache/hf
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential curl \
    && rm -rf /var/lib/apt/lists/*
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu
COPY requirements/ requirements/
RUN pip install --index-url ${TORCH_INDEX} torch \
    && pip install -r requirements/api.txt -r requirements/eval.txt -r requirements/dev.txt
COPY pyproject.toml .
COPY src/ src/
RUN pip install --no-deps -e .
RUN useradd -m app && mkdir -p /cache/hf /app/var /app/.cache && chown -R app /app /cache
USER app
EXPOSE 8000
CMD ["uvicorn", "legalrag.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### 4.4 `docker/web.Dockerfile` và `docker/nginx.conf`

```dockerfile
FROM node:20-alpine AS build
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ .
RUN npm run build

FROM nginx:alpine
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
```

```nginx
server {
  listen 80;
  root /usr/share/nginx/html;
  index index.html;

  location /api/ {
    proxy_pass http://api:8000/api/;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_buffering off;          # bắt buộc cho SSE
    proxy_cache off;
    proxy_read_timeout 600s;
    add_header X-Accel-Buffering no;
  }
  location / { try_files $uri /index.html; }
}
```

### 4.5 Lệnh thường dùng (`Makefile` bọc các lệnh này)

```bash
cp .env.example .env                              # chọn PROFILE, COMPOSE_PROFILES (ví dụ cpu)
docker compose build
docker compose run --rm tools download-models     # GGUF + embedding + reranker đã được phê duyệt
docker compose run --rm tools data                # download → parse → subset → split → chunk
docker compose run --rm tools index               # BM25 + FAISS
docker compose up -d                              # COMPOSE_PROFILES trong .env quyết định server LLM
# mở http://localhost:3000
docker compose run --rm tools eval-ret --config configs/experiments/e03_hybrid_rerank.yaml
docker compose run --rm tools eval-conv
```

### 4.6 Bảng chọn phần cứng

| Máy | `COMPOSE_PROFILES` | Ghi chú |
|---|---|---|
| Chỉ CPU | `cpu` | Mặc định. Qwen 1.5B khi phát triển, 3B khi demo |
| NVIDIA, Linux hoặc Windows (Docker Desktop + WSL2) | `nvidia` | Cần NVIDIA Container Toolkit (Linux) hoặc driver hỗ trợ WSL2 |
| AMD, Linux | `vulkan` hoặc `rocm` | RX 9060 XT: thử `vulkan` trước; `rocm` phụ thuộc image có hỗ trợ RDNA 4 |
| AMD, Windows | `external` | Docker Desktop không chuyển GPU AMD vào container. Chạy `llama-server` bản Vulkan trên host rồi trỏ `LLM_BASE_URL` |
| Kaggle | không dùng Docker | §4.9 |

Embedding và reranker chạy **trong container `api`** trên CPU theo mặc định. Muốn chạy trên GPU NVIDIA: build với `TORCH_INDEX` của bản CUDA, thêm `deploy.resources.reservations.devices` cho `api` và đặt `device.embed: cuda` trong profile.

### 4.7 Chế độ phát triển (`docker-compose.dev.yml`)

- `api`: mount `./src`, chạy `uvicorn legalrag.api.main:app --reload --host 0.0.0.0`, mở cổng 8000.
- `web`: thay bằng dịch vụ `node:20` chạy `npm run dev -- --host`, mở cổng 5173; `vite.config.ts` proxy `/api` tới `http://api:8000`.
- Lệnh: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up`.

### 4.8 Acceptance cho Docker (kiểm tra ở T00, T08, T26)

- [ ] `docker compose build` thành công trên máy sạch, không cần cài Python hay Node ngoài Docker.
- [ ] `docker compose up -d` với profile `cpu`: ba dịch vụ healthy trong 3 phút sau khi model đã có.
- [ ] `curl localhost:3000/api/health` trả JSON hợp lệ qua nginx.
- [ ] Dừng `llm` thì `api` vẫn sống và `/api/health` báo `llm: down`.
- [ ] Không có file nào của `data/`, `models/`, `.env` nằm trong image (`docker history`, `.dockerignore`).

### 4.9 Kaggle (không Docker)

Cài `requirements/gpu.txt`, clone repo, đưa `data/processed` và `index/` vào Kaggle Dataset, chạy server LLM nền (`python -m llama_cpp.server` hoặc vLLM, **CẦN XÁC MINH** phiên bản hỗ trợ GPU T4), đặt `PROFILE=kaggle_gpu` rồi gọi cùng CLI `python -m legalrag.cli ...`. Tải `results/` và `.cache/` về trước khi phiên kết thúc.

---

## 5. Cấu hình

**Thứ tự ưu tiên (thấp đến cao):** `default.yaml` < `retrieval.yaml`/`generation.yaml` < `profiles/<PROFILE>.yaml` < `experiments/<exp>.yaml` < biến môi trường < tham số CLI. `config.py` trả về một dataclass `Settings` đã kiểm tra kiểu và ghi toàn bộ cấu hình cuối cùng vào `results/runs/<exp>/config.yaml`.

```yaml
# configs/generation.yaml (mặc định)
llm:
  base_url: ${LLM_BASE_URL}        # nội suy từ biến môi trường
  model: ${LLM_MODEL}
  temperature: 0
  max_new_tokens: 300
analyzer:
  model: ${LLM_MODEL}
  skip_on_first_turn: true
  max_retries: 2
context:
  max_ctx_tokens: 3072
  budget: {system: 300, summary: 200, recent_turns: 600, sources: 1500, answer: 500}
  recent_turns: 3
  summarize_every: 6
  chars_per_token: 2.5             # xấp xỉ bảo thủ; hiệu chuẩn ở T02
rejection:
  threshold: null                  # điền sau T09 (calibration.json)
app_options:                       # giới hạn hợp lệ cho options từ client
  context_articles: {min: 2, max: 5, default: 3}
  rerank: {default: true}
cache: {enabled: true, path: .cache/llm.sqlite}
```

```yaml
# configs/profiles/cpu.yaml
profile: cpu
device: {embed: cpu, rerank: cpu, dtype: float32, batch_size: 16}
retrieval: {corpus_size: small, rerank_top_n: 10, context_articles: 3, max_chars_per_article: 1500}
```

Các profile còn lại theo §10 (phụ lục) của tài liệu kế hoạch trước: `kaggle_gpu` dùng `corpus_size: full`, `rerank_top_n: 20`, `context_articles: 5`, `device: cuda`, `dtype: float16`.

---

## 6. Hợp đồng dữ liệu

### 6.1 Tệp JSONL (kết quả xử lý dữ liệu)

```
articles.jsonl      {law_id, law_key, article_id, title, text, law_type, law_year, alias_ids}
chunks_<strategy>.jsonl  {chunk_id, law_id, law_key, article_id, clause, text, parent_id, n_tokens}
questions_<split>.jsonl  {qid, text, gold:[{law_key, article_id}], split, official_split, has_penalty_word}
oos_questions.jsonl      {qid, text, kind: "held_out_law" | "off_topic"}
conversations.jsonl      {conv_id, split, turns:[{user, turn_type, gold_standalone, gold_articles}]}
   turn_type ∈ standalone | follow_up | topic_switch | ambiguous | out_of_scope | meta
```

`chunk_id = "{law_id}|{article_id}|{k}"`, `k` là số thứ tự chunk trong Điều.

**Cấu trúc dữ liệu nguồn (đã xác nhận ngày 07/12/2026):** `corpus.jsonl` gồm `{_id, title, text}` với `_id = "<law_id>+<article_id>"` (ví dụ `01/2009/tt-bnn+1`), tách bằng `rsplit("+", 1)`; `title` dạng "Điều 1. Phạm vi áp dụng". `queries.jsonl` gồm `{_id, text}`. `qrels/train.jsonl` và `qrels/test.jsonl` gồm `{query-id, corpus-id, score}` (score luôn là 1). `law_key` là khóa chuẩn hóa của `law_id` (chữ thường, `đ` thành `d`, bỏ dấu), dùng để so khớp, gộp bản trùng và chia tập; `law_id` giữ dạng hiển thị gốc. `law_type` là phần sau dấu `/` cuối (`nđ-cp`, `tt-btc`, `qh13`...); `law_year` lấy bằng regex `/(\d{4})/` (có thể rỗng).

### 6.2 SQLite của ứng dụng (`var/app.db`)

```sql
PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;

CREATE TABLE conversations(
  id TEXT PRIMARY KEY,                       -- uuid4
  title TEXT NOT NULL,
  mode TEXT NOT NULL DEFAULT 'qa',           -- qa | search
  summary TEXT NOT NULL DEFAULT '',          -- tóm tắt ý định người dùng (memory.py)
  cited_json TEXT NOT NULL DEFAULT '[]',     -- điều đã trích ở lượt gần nhất
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE messages(
  id TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('user','assistant')),
  content TEXT NOT NULL,
  route_json TEXT, sources_json TEXT, trace_json TEXT,   -- chỉ có ở tin nhắn assistant
  rejected INTEGER NOT NULL DEFAULT 0,
  truncated INTEGER NOT NULL DEFAULT 0,                  -- người dùng bấm dừng
  feedback INTEGER CHECK(feedback IN (-1, 1)),
  created_at TEXT NOT NULL,
  UNIQUE(conversation_id, seq)
);
CREATE INDEX idx_messages_conv ON messages(conversation_id, seq);
```

Quy tắc: thời gian lưu dạng ISO 8601 UTC; xóa hội thoại xóa luôn tin nhắn (cascade); `title` ban đầu là 48 ký tự đầu của câu hỏi đầu tiên (không gọi LLM).

---

## 7. Đặc tả API

Tiền tố `/api`. Không có xác thực (ứng dụng cục bộ một người dùng); CORS chỉ cho phép origin của `web` và `localhost:5173`. Lỗi trả JSON `{ "error": { "code": "...", "message": "..." } }`.

### 7.1 Danh sách endpoint

| Method | Đường dẫn | Mô tả |
|---|---|---|
| GET | `/health` | Trạng thái dịch vụ (§7.4) |
| GET | `/config` | Thông tin hiển thị: profile, tên model, `corpus_label`, `snapshot_year`, giới hạn `options` |
| GET | `/conversations?q=` | Danh sách hội thoại, mới nhất trước, lọc theo tiêu đề |
| POST | `/conversations` | Tạo hội thoại rỗng `{mode?}` |
| GET | `/conversations/{id}` | Hội thoại kèm toàn bộ tin nhắn |
| PATCH | `/conversations/{id}` | Đổi tên `{title}` (1–80 ký tự) hoặc `{mode}` |
| DELETE | `/conversations/{id}` | Xóa |
| POST | `/chat` | Gửi tin nhắn, trả `text/event-stream` (§7.2) |
| POST | `/search` | Chỉ truy hồi, không LLM: `{query, k?, options?}` → `{hits, timings}` |
| POST | `/messages/{id}/feedback` | `{value: -1 | 0 | 1}` (0 là gỡ phản hồi) |
| GET | `/conversations/{id}/export?format=md` | P2: xuất Markdown |

### 7.2 `POST /api/chat`

```json
{
  "conversation_id": "uuid | null",      // null thì tạo mới
  "message": "string (1..2000 ký tự)",
  "mode": "qa | search",
  "options": { "rerank": true, "context_articles": 3 },   // kiểm tra theo app_options
  "regenerate_of": "message_id | null"   // sinh lại: xóa tin assistant đó và chạy lại với temperature 0.3
}
```

Phản hồi là luồng SSE; client dùng `fetch` + `ReadableStream` (không dùng `EventSource` vì cần POST). Hủy bằng `AbortController`; server phát hiện ngắt kết nối (`request.is_disconnected()`), dừng sinh, lưu phần đã có với `truncated=1`.

### 7.3 Sự kiện SSE

| `event` | `data` (JSON) | Ý nghĩa |
|---|---|---|
| `meta` | `{conversation_id, user_message_id, assistant_message_id}` | Gửi đầu tiên |
| `status` | `{step: "queued\|analyze\|retrieve\|rerank\|generate", state: "start\|done", ms?}` | Tiến trình, để vẽ ProcessPanel |
| `route` | `{type, standalone_q, clarify_q}` | Kết quả analyzer; UI hiện "Câu hỏi được hiểu là…" |
| `sources` | `{items: [{n, law_id, article_id, title, text, score, rank}]}` | `n` là số trích dẫn bắt đầu từ 1 |
| `token` | `{text}` | Mảnh văn bản sinh ra |
| `notice` | `{code, message}` | Ví dụ `llm_unavailable` (hạ xuống chế độ search) |
| `final` | `{answer, citations: [n...], rejected, reason, truncated, timings: {analyze_ms, retrieve_ms, rerank_ms, generate_ms, total_ms}}` | Kết thúc thành công |
| `error` | `{code, message}` | Lỗi giữa chừng; sau đó đóng luồng |

Thứ tự bình thường (qa): `meta → status(analyze) → route → status(retrieve) → status(rerank) → sources → status(generate) → token* → final`. Các route không cần truy hồi (`chao_hoi`, `lam_ro`, `ngoai_pham_vi`, `meta`) bỏ qua các bước giữa và phát `token`/`final` ngắn.

### 7.4 `GET /api/health`

```json
{ "status": "ok | degraded | down",
  "llm": "up | down", "index": "loaded | missing",
  "embed": "loaded | loading | error", "rerank": "loaded | disabled | error",
  "version": "git sha hoặc tag" }
```

`degraded` khi LLM down nhưng index còn; `down` khi index thiếu. HTTP luôn 200 để healthcheck Docker đọc được JSON; healthcheck chỉ fail khi tiến trình không trả lời.

---

## 8. Tính năng chi tiết của ứng dụng

Mỗi tính năng có: hành vi, trường hợp biên, Acceptance. ID `F` được tham chiếu trong các task ở §10.

### F01. Chat nhiều lượt có streaming (P0)

- Người dùng nhập câu hỏi, nhấn Enter (Shift+Enter xuống dòng). Tin nhắn người dùng hiện ngay; tin nhắn trợ lý hiện khung rỗng với chỉ báo đang xử lý, rồi chữ chảy ra theo sự kiện `token`.
- Hội thoại được lưu sau mỗi lượt. Mở lại hội thoại cũ thì lịch sử, nguồn và trạng thái (tóm tắt, điều đã trích) khôi phục đầy đủ để hỏi tiếp.
- Độ dài câu hỏi 1 đến 2000 ký tự; trống hoặc toàn khoảng trắng thì nút Gửi bị vô hiệu.
- Trường hợp biên: gửi khi đang sinh thì vô hiệu Gửi (hiện nút Dừng); mất kết nối giữa chừng thì hiện lỗi ngay tại tin nhắn kèm nút "Thử lại"; tải lại trang khi đang sinh thì lượt đó hiển thị là bị ngắt (`truncated`).
- [ ] Hỏi ba câu liên tiếp trong một hội thoại, tải lại trang, lịch sử vẫn đủ và hỏi tiếp được.

### F02. Bảng quá trình xử lý (P0)

- Phía trên mỗi câu trả lời có một khối thu gọn "Quá trình xử lý" (giống khối "đã suy nghĩ" của DeepSeek). Khi đang chạy thì mở và cập nhật theo sự kiện `status`: Phân tích câu hỏi, Tìm điều luật, Xếp hạng lại, Viết câu trả lời; mỗi bước có biểu tượng đang chạy hoặc hoàn tất và thời gian (ms).
- Khi xong, tự thu gọn thành một dòng: "Quá trình xử lý · 4,2 giây". Bấm để mở lại. Bước bị bỏ qua (ví dụ không rerank) hiển thị là "Bỏ qua".
- Lưu `trace_json` để mở lại hội thoại cũ vẫn thấy.
- [ ] Trong lúc sinh thấy từng bước chuyển trạng thái; sau khi xong khối tự thu gọn.

### F03. Hiểu câu hỏi nối tiếp (P0)

- Từ lượt thứ hai, analyzer viết lại câu hỏi thành câu độc lập. Giao diện hiển thị dòng nhỏ trong khối quá trình: "Câu hỏi được hiểu là: …" (chỉ khi câu viết lại khác câu gốc).
- Phân loại lượt: `phap_ly`, `chao_hoi`, `ngoai_pham_vi`, `lam_ro`, `meta`. Đổi chủ đề giữa chừng phải được nhận ra (câu mới không bị kéo theo ngữ cảnh cũ).
- Analyzer lỗi định dạng thì thử lại tối đa 2 lần, sau đó dùng câu gốc và coi là `phap_ly` (ghi vào trace là `fallback`).
- [ ] Trên 5 hội thoại mẫu, câu nối tiếp được hiểu đúng và truy hồi ra đúng điều luật.

### F04. Trích dẫn và bảng nguồn (P0)

- Câu trả lời chứa `[n]`. `Markdown` thay mỗi `[n]` hợp lệ bằng chip bấm được hiện "Điều {article_id}"; `[n]` không có trong nguồn bị loại khỏi hiển thị và ghi vào trace là `invalid_citation`.
- Bấm chip hoặc nút "Nguồn (k)" dưới câu trả lời mở `SourcesDrawer` bên phải: mỗi nguồn là một thẻ gồm "Điều {article_id} · {law_id viết hoa} · {law_year}" (ví dụ "Điều 6 · 100/2019/NĐ-CP · 2019"), đoạn văn gốc (rút gọn 6 dòng, có "Xem thêm"), điểm và thứ hạng. Nguồn đã được trích dẫn có nhãn "Đã trích dẫn"; nguồn chỉ được truy hồi nhưng không trích có kiểu mờ hơn.
- Bấm chip làm cuộn tới và nhấn nguồn tương ứng trong drawer.
- [ ] Mỗi câu trả lời có trích dẫn hiển thị chip; bấm mở đúng nguồn.

### F05. Hai chế độ: Hỏi đáp và Chỉ tìm điều luật (P0)

- Nhóm nút chuyển chế độ nằm dưới ô nhập. `Hỏi đáp` chạy toàn bộ pipeline; `Chỉ tìm điều luật` gọi truy hồi và hiển thị danh sách thẻ nguồn trong tin nhắn trợ lý, không gọi LLM (nhanh, không có nguy cơ bịa).
- Chế độ lưu theo hội thoại. Đổi chế độ giữa chừng áp dụng cho lượt kế tiếp.
- Chế độ tìm kiếm vẫn dùng analyzer nếu LLM sống để viết lại câu nối tiếp; nếu LLM down thì dùng câu gốc.
- [ ] Chuyển chế độ, cùng một câu hỏi cho kết quả đúng kiểu (có và không có đoạn trả lời).

### F06. Từ chối khi thiếu căn cứ (P0)

- Nếu điểm rerank cao nhất dưới `rejection.threshold`, không gọi LLM sinh; trả tin nhắn từ chối cố định kèm gợi ý hành động: "Không tìm thấy căn cứ trong các văn bản hiện có. Hãy nêu rõ tên luật, hoặc chuyển sang chế độ Chỉ tìm điều luật."
- Tin nhắn từ chối có kiểu hiển thị riêng (viền trái 4px màu secondary), `rejected=1` trong DB. Vẫn hiển thị 3 nguồn gần nhất trong drawer để người dùng tự đánh giá, nhưng không trích dẫn.
- Nếu LLM tự trả lời "không đủ thông tin" dù vượt ngưỡng, kết quả cũng gắn `rejected=1` (nhận ra bằng cụm cố định trong prompt).
- [ ] Câu hỏi ngoài phạm vi và câu thuộc held-out law bị từ chối; câu trong phạm vi không bị từ chối oan quá ngưỡng đã hiệu chuẩn.

### F07. Hỏi làm rõ (P1)

- Khi analyzer trả `lam_ro`, trợ lý đặt đúng một câu hỏi làm rõ (`clarify_q`), không truy hồi. Lượt tiếp theo của người dùng được ghép với câu gốc qua cơ chế viết lại thông thường.
- Tối đa một lần làm rõ liên tiếp để tránh vòng lặp; lần thứ hai thì cứ truy hồi bằng câu tốt nhất có thể.
- [ ] Câu hỏi mơ hồ trong tập mẫu nhận được một câu hỏi làm rõ.

### F08. Hỏi về câu trả lời trước (P1)

- Loại `meta` ("Điều đó nằm ở đâu?", "Cho tôi xem nguyên văn"): trả lời bằng cách đọc `cited` đã lưu trong state, hiển thị lại các nguồn, không truy hồi mới.
- [ ] Hỏi "điều đó nằm ở đâu" sau một câu trả lời thì nhận lại đúng điều luật vừa trích.

### F09. Lịch sử hội thoại (P0)

- Thanh bên liệt kê hội thoại nhóm theo "Hôm nay", "7 ngày qua", "Cũ hơn", mới nhất trước. Ô "Tìm cuộc trò chuyện" lọc theo tiêu đề (không phân biệt dấu thanh nếu làm được, **P2**; tối thiểu lọc theo chuỗi con).
- Mỗi mục có menu: Đổi tên (sửa tại chỗ, Enter lưu, Esc hủy), Xóa (hộp xác nhận "Xóa cuộc trò chuyện này? Không thể hoàn tác.").
- Nút "Cuộc trò chuyện mới" luôn ở đầu thanh bên; hội thoại chưa có tin nhắn không được lưu vào DB (tạo khi gửi tin đầu tiên).
- Xóa hội thoại đang mở thì chuyển về màn hình chào.
- [ ] Tạo, đổi tên, tìm, xóa hội thoại hoạt động và bền qua tải lại trang.

### F10. Màn hình chào và gợi ý (P0)

- Hội thoại trống hiển thị tiêu đề lớn (h1 50px), một dòng mô tả và 4 thẻ câu hỏi gợi ý. Bấm thẻ thì gửi câu đó ngay. Gợi ý lấy từ cấu hình (`generation.yaml: app.suggestions`, trả qua `/api/config`), chỉ gồm câu đã được kiểm chứng hệ thống trả lời đúng với corpus hiện tại, và không chứa mức phạt hay số liệu dễ thay đổi.
- [ ] Bốn gợi ý hiển thị, bấm một gợi ý thì hội thoại bắt đầu.

### F11. Dừng, sinh lại, sao chép, phản hồi (P1)

- **Dừng:** nút vuông thay cho nút Gửi khi đang sinh (hoặc phím Esc); lưu phần đã có, gắn "(đã dừng)".
- **Sinh lại:** dưới tin nhắn cuối của trợ lý; gửi `regenerate_of`; thay nội dung bằng kết quả mới (temperature 0.3), giữ truy hồi như cũ.
- **Sao chép:** chép văn bản trả lời kèm danh sách nguồn dạng chữ; toast "Đã sao chép".
- **Phản hồi:** nút hữu ích, chưa hữu ích; bấm lại để gỡ; lưu vào `messages.feedback`.
- [ ] Bốn thao tác hoạt động; phản hồi còn sau khi tải lại.

### F12. Tùy chọn nâng cao và ngăn Trace (P1)

- `SettingsDrawer` (mở từ biểu tượng bánh răng trên đầu khung chat): bật/tắt rerank, số điều luật đưa vào ngữ cảnh (2 đến 5), hiển thị thông tin chỉ đọc (profile, tên model, kích thước corpus, năm bản chụp dữ liệu). Giá trị lưu ở `localStorage` và gửi kèm mỗi request; server kiểm tra biên.
- `TraceDrawer` (bấm "Chi tiết" trong khối quá trình): danh sách ứng viên trước và sau rerank với điểm, câu viết lại, thời gian từng bước, số token ước lượng của prompt. Dùng khi demo ablation và phân tích lỗi.
- [ ] Tắt rerank thì sự kiện `status(rerank)` báo bỏ qua và kết quả vẫn hợp lệ.

### F13. Suy giảm có kiểm soát (P0)

| Tình huống | Hành vi |
|---|---|
| LLM down | Banner "Mô hình ngôn ngữ chưa sẵn sàng. Đang dùng chế độ Chỉ tìm điều luật." Gửi tin vẫn chạy ở chế độ `search`, sự kiện `notice(llm_unavailable)` |
| Index thiếu | Banner lỗi và vô hiệu ô nhập, nêu lệnh khắc phục: "Chưa có chỉ mục. Chạy `make index` rồi tải lại trang." |
| Hàng đợi (đang có lượt khác sinh) | Sự kiện `status(queued)`, hiển thị "Đang chờ lượt trước hoàn thành…" |
| Lỗi mạng giữa chừng | Tin nhắn lỗi tại chỗ có nút "Thử lại" |
| Quá giờ (timeout 120 giây cho sinh) | Dừng, báo "Mô hình trả lời quá lâu. Thử lại với model nhỏ hơn hoặc ít điều luật hơn." |

- [ ] Tắt dịch vụ `llm` khi giao diện đang mở thì banner xuất hiện trong 30 giây và chế độ tìm kiếm vẫn hoạt động.

### F14. Cảnh báo pháp lý và nhãn dữ liệu (P0)

- Dòng nhỏ cố định dưới ô nhập: "Chỉ để tham khảo, không phải tư vấn pháp lý. Dữ liệu là bản chụp năm {snapshot_year} và có thể đã thay đổi." `snapshot_year` lấy từ `/api/config`.
- Mỗi nguồn trong drawer hiển thị số hiệu và năm ban hành để người dùng kiểm chứng ở nguồn chính thức.
- `snapshot_year` = 2021 (năm ban hành lớn nhất trong corpus), lấy từ `/api/config`. Năm ban hành của từng văn bản chỉ là thông tin, không có ngưỡng cảnh báo riêng cho từng văn bản (§1.4). Ứng dụng không nêu "văn bản còn hiệu lực hay không".
- [ ] Dòng cảnh báo luôn hiển thị, không bị che bởi ô nhập ở mọi kích thước màn hình.

### F15. Xuất hội thoại (P2)

- Menu của hội thoại có "Xuất Markdown": tải file `.md` gồm câu hỏi, trả lời và danh sách nguồn có số hiệu.

### F16. Phím tắt, trợ năng, đáp ứng (P1)

- Enter gửi; Shift+Enter xuống dòng; Esc dừng sinh hoặc đóng drawer; `/` đưa con trỏ vào ô nhập từ bất kỳ đâu (trừ khi đang gõ).
- Toàn bộ điều khiển dùng được bằng bàn phím, có vòng focus nhìn thấy; vùng chữ chảy có `aria-live="polite"`; nút chỉ có biểu tượng đều có `aria-label` tiếng Việt.
- Dưới 768px: thanh bên thu thành ngăn trượt (nút menu), SourcesDrawer thành lớp phủ toàn màn hình.
- [ ] Đi hết luồng "hỏi, xem nguồn, đổi tên hội thoại" chỉ bằng bàn phím; không có cuộn ngang ở chiều rộng 360px.

---

## 9. Đặc tả giao diện (tương tự giao diện chat của DeepSeek)

Mục tiêu: **bố cục và hành vi** giống ứng dụng chat của DeepSeek (thanh bên lịch sử, cột chat ở giữa, ô nhập lớn ở đáy, khối quá trình xử lý thu gọn được), nhưng **không sao chép logo, hình ảnh hay biểu trưng** của họ. Biểu trưng riêng: ô vuông màu primary chứa biểu tượng cán cân (`lucide-react`: `Scale`).

### 9.1 Mã thiết kế (design tokens)

Giá trị **cho sẵn** là bắt buộc. Giá trị **suy ra** là đề xuất để hoàn thiện giao diện; không thêm màu nào ngoài danh sách này.

| Token | Giá trị | Nguồn | Dùng cho |
|---|---|---|---|
| `--color-primary` | `#4176E6` | Cho sẵn | Nút chính, chip, vòng focus, viền mục đang chọn |
| `--color-secondary` | `#152443` | Cho sẵn | Tiêu đề, chữ nhấn mạnh, chữ trên nền tint |
| `--color-accent` | `#4176E6` | Cho sẵn | Điểm nhấn (trùng primary) |
| `--color-bg` | `#F9F8F8` | Cho sẵn | Nền trang, vùng chat |
| `--color-text` | `#575757` | Cho sẵn | Chữ thân bài |
| `--color-link` | `#4176E6` | Cho sẵn | Liên kết (luôn gạch chân) |
| `--color-surface` | `#FFFFFF` | Suy ra | Thanh bên, ô nhập, thẻ, drawer |
| `--color-border` | `#E4E2E2` | Suy ra | Đường viền 1px |
| `--color-border-strong` | `#C9C7C7` | Suy ra | Viền ô nhập khi hover |
| `--color-primary-hover` | `#3562C4` | Suy ra | Hover của nút chính |
| `--color-primary-tint` | `#EAEEF7` | Suy ra | Nền tin nhắn người dùng, mục đang chọn, chip |
| `--color-muted` | `#6B6B6B` | Suy ra | Chữ phụ, nhãn thời gian (tương phản khoảng 5:1) |
| `--color-danger` / `--color-danger-tint` | `#B42318` / `#FBEAE8` | Suy ra | Lỗi |

**Lưu ý tương phản (tính tay, cần kiểm tra lại bằng công cụ):** `#575757` trên `#F9F8F8` khoảng 6,8:1, đạt. `#4176E6` trên nền sáng chỉ khoảng 4,0 đến 4,2:1, thấp hơn 4,5:1 của WCAG AA cho chữ nhỏ. Biện pháp: liên kết luôn gạch chân; chữ nhỏ trên nền sáng dùng `--color-secondary`; nút chính dùng chữ trắng đậm (weight 600). Ghi quyết định này vào `docs/decisions.md`.

### 9.2 `web/src/styles/tokens.css`

```css
:root {
  --color-primary: #4176E6;  --color-secondary: #152443;  --color-accent: #4176E6;
  --color-bg: #F9F8F8;       --color-text: #575757;        --color-link: #4176E6;
  --color-surface: #FFFFFF;  --color-border: #E4E2E2;      --color-border-strong: #C9C7C7;
  --color-primary-hover: #3562C4;  --color-primary-tint: #EAEEF7;  --color-muted: #6B6B6B;
  --color-danger: #B42318;   --color-danger-tint: #FBEAE8;

  --font-body: "DM Sans Variable", "DM Sans", system-ui, sans-serif;
  --font-heading: "Montserrat Variable", "Montserrat", system-ui, sans-serif;

  --fs-caption: 12px;  --lh-caption: 16px;
  --fs-body: 14px;     --lh-body: 20px;
  --fs-h3: 16px;       --lh-h3: 24px;      /* tiêu đề trong nội dung markdown */
  --fs-h1: 50px;       --lh-h1: 56px;      /* màn hình chào */
  --fs-h2: 50px;       --lh-h2: 56px;

  --space-1: 4px;  --space-2: 8px;  --space-3: 12px;  --space-4: 16px;  --space-5: 20px;
  --space-6: 24px; --space-8: 32px; --space-10: 40px; --space-12: 48px;  --space-16: 64px;

  --radius: 0;     /* mọi thành phần vuông góc, theo yêu cầu */
  --sidebar-w: 260px;  --header-h: 56px;  --column-w: 768px;  --drawer-w: 360px;
}
*, *::before, *::after { border-radius: 0 !important; box-sizing: border-box; }
html, body { margin: 0; background: var(--color-bg); color: var(--color-text);
  font: 400 var(--fs-body)/var(--lh-body) var(--font-body); }
```

Phông được cài bằng `@fontsource-variable/dm-sans` và `@fontsource-variable/montserrat` (import trong `main.tsx`), **không tải từ CDN**, để chạy được khi không có Internet trong Docker.

### 9.3 Chữ

| Vai trò | Phông | Cỡ / dòng | Độ đậm |
|---|---|---|---|
| Thân bài, ô nhập, nút | DM Sans | 14 / 20 | 400 (nhãn nút 500 đến 600) |
| Chú thích, thời gian, điểm | DM Sans | 12 / 16 | 400 |
| h1, h2 (màn hình chào) | Montserrat | 50 / 56 | 700 (h1), 600 (h2) |
| Tiêu đề trong nội dung câu trả lời | Montserrat | 16 / 24 (h1 đến h3 đều quy về cỡ này) | 600 |
| Tên ứng dụng ở thanh bên | Montserrat | 16 / 24 | 600 |

**Quyết định cần ghi lại:** h1 và h2 cỡ 50px chỉ dùng ở màn hình chào và trạng thái rỗng. Ở màn hình dưới 768px dùng `clamp(28px, 8vw, 50px)`. Heading trong markdown của câu trả lời không dùng 50px vì sẽ phá bố cục chat.

Độ dài dòng của câu trả lời tối đa khoảng 80 ký tự (`max-width` của cột 768px là phù hợp ở 14px). Không dùng chữ in hoa toàn bộ cho nhãn.

### 9.4 Bố cục

```
┌───────────────┬──────────────────────────────────────────────┬──────────────┐
│ ■ Trợ lý      │ Tiêu đề hội thoại                       ⚙    │ Nguồn (3)    │
│   pháp luật   │──────────────────────────────────────────────│ ┌──────────┐ │
│ [Cuộc trò     │                          ┌─────────────────┐ │ │Đã trích  │ │
│  chuyện mới]  │                          │ Câu hỏi của tôi │ │ │Điều 12 · │ │
│ [Tìm cuộc ..] │                          └─────────────────┘ │ │ 45/2019  │ │
│               │ ■ ▸ Quá trình xử lý · 4,2 giây               │ │ Nội dung…│ │
│ Hôm nay       │ Câu trả lời có chip [1] [2] …                │ └──────────┘ │
│  ▌Hợp đồng…   │ ⧉ Sao chép  ↻ Sinh lại  👍 👎  Nguồn (3)      │ ┌──────────┐ │
│   Nghỉ việc…  │                                              │ │ Điều 9   │ │
│ 7 ngày qua    │ ┌──────────────────────────────────────────┐ │ └──────────┘ │
│   …           │ │ Nhập câu hỏi về văn bản pháp luật        │ │              │
│               │ │ [Hỏi đáp|Chỉ tìm điều luật]          [▲] │ │              │
│ ● Sẵn sàng·CPU│ └──────────────────────────────────────────┘ │              │
│               │ Chỉ để tham khảo, không phải tư vấn pháp lý… │              │
└───────────────┴──────────────────────────────────────────────┴──────────────┘
```

- Thanh bên 260px, nền `--color-surface`, viền phải 1px. Cột chat chiếm phần còn lại, nội dung giữa màn hình rộng tối đa 768px, đệm ngang 16px (24px từ 1024px).
- Đầu khung chat cao 56px: tiêu đề hội thoại (cắt bằng dấu ba chấm) bên trái, bánh răng bên phải.
- Ô nhập dính đáy, nền `--color-surface`, viền 1px `--color-border`; khi focus viền đổi thành `--color-primary`. Textarea tự giãn từ 2 đến 8 dòng. Hàng dưới trong ô nhập: nhóm chuyển chế độ bên trái, nút Gửi bên phải.
- Drawer nguồn rộng 360px, đẩy cột chat sang trái trên màn hình rộng, là lớp phủ trên di động. Đây là chỗ duy nhất dùng bóng đổ nhẹ; còn lại cấu trúc thể hiện bằng viền.

### 9.5 Thành phần

| Thành phần | Hình thức và hành vi |
|---|---|
| `Sidebar` | Biểu trưng (ô vuông 28px nền primary, biểu tượng trắng) và tên bằng Montserrat. Nút "Cuộc trò chuyện mới": cao 40px, nền primary, chữ trắng đậm, rộng hết cột. Ô tìm kiếm cao 36px. Chân thanh bên: chấm trạng thái (xanh sẵn sàng, vàng suy giảm, đỏ lỗi) và nhãn profile ("CPU", "GPU") lấy từ `/api/config`. |
| `ConversationList` | Nhóm theo ngày, tên nhóm cỡ 12px màu muted. Mục cao 36px, hover hiện nút "⋯". Mục đang chọn: nền `--color-primary-tint`, viền trái 2px `--color-secondary`, chữ secondary. |
| `UserMessage` | Căn phải, rộng tối đa 80%, nền `--color-primary-tint`, chữ `--color-secondary`, đệm 12px 16px. Không có avatar. |
| `AssistantMessage` | Căn trái, không khung, biểu trưng vuông 28px ở trái, nội dung nằm trên nền trang. Gồm: `ProcessPanel`, nội dung markdown, hàng thao tác (§F11), chip trích dẫn. |
| `ProcessPanel` | Tiêu đề bấm để thu gọn/mở, có mũi tên xoay. Khi chạy: từng bước một dòng (biểu tượng, nhãn, ms). Viền trái 2px `--color-border`, chữ 12–14px màu muted. |
| `CitationChip` | Ô vuông nhỏ chiều cao 20px, đệm ngang 6px, nền `--color-primary-tint`, viền 1px `--color-primary`, chữ `--color-secondary` cỡ 12px: "Điều 12". Bấm mở drawer tại nguồn đó. |
| `Markdown` | `react-markdown` + `remark-gfm`, **không cho HTML thô** (không dùng `rehype-raw`). Danh sách, bảng, in đậm, mã. Liên kết gạch chân `--color-link`, mở tab mới (`rel="noopener noreferrer"`). |
| `SourcesDrawer` | Tiêu đề "Nguồn (k)" và nút đóng. Mỗi thẻ: nền surface, viền 1px; dòng đầu "Điều {article_id} · {law_id viết hoa} · {law_year}" đậm; đoạn văn 6 dòng + "Xem thêm"; chân thẻ: điểm và thứ hạng cỡ 12px; nhãn "Đã trích dẫn" nền tint. |
| `Composer` | Như §9.4. Nút Gửi vuông 32px nền primary, biểu tượng mũi tên trắng; khi đang sinh đổi thành ô vuông "Dừng"; vô hiệu hóa thì nền `--color-border`. Đếm ký tự hiện khi trên 1800. |
| `ModeToggle` | Hai nút vuông liền nhau: "Hỏi đáp", "Chỉ tìm điều luật". Chế độ đang chọn nền primary-tint, viền primary, chữ secondary. |
| `WelcomeScreen` | h1 50px màu secondary: "Bạn cần tra cứu quy định nào?" Dòng mô tả 14px: "Hỏi bằng tiếng Việt. Mỗi câu trả lời kèm điều luật được trích dẫn." Lưới 2×2 thẻ gợi ý (surface, viền, đệm 16px). |
| `DisclaimerBar` | Chữ 12px màu muted, giữa, dưới ô nhập. |
| `StatusBanner` | Dải trên đầu khung chat: nền `--color-danger-tint` (lỗi) hoặc `--color-primary-tint` (thông tin), chữ secondary, có hành động nếu cần. |
| `Toast` | Dưới giữa màn hình, nền secondary chữ trắng, tự ẩn sau 3 giây; có `role="status"`. |

### 9.6 Trạng thái và chuyển động

- **Đang tải danh sách:** 5 dòng khung xương (ô vuông xám nhạt) trong thanh bên. **Đang chờ token đầu:** ba chấm vuông nhấp nháy cạnh biểu trưng. **Đang chảy chữ:** con trỏ vuông nhấp nháy ở cuối.
- Chuyển động chỉ đáp ứng thao tác của người dùng: drawer trượt 160ms, khối quá trình mở/thu gọn 120ms. Không có hiệu ứng hiện dần khi tải trang. Tôn trọng `prefers-reduced-motion` (tắt hết, kể cả nhấp nháy).
- **Tự cuộn:** đang sinh thì bám đáy; người dùng cuộn lên thì dừng bám và hiện nút "Xuống cuối" (`useAutoScroll`).
- **Trạng thái rỗng:** thanh bên chưa có hội thoại hiện "Chưa có cuộc trò chuyện nào. Đặt câu hỏi đầu tiên để bắt đầu."
- **Lỗi:** nêu rõ điều gì sai và cách khắc phục, không xin lỗi chung chung. Ví dụ: "Không kết nối được máy chủ. Kiểm tra dịch vụ đã chạy rồi bấm Thử lại."

### 9.7 Văn bản giao diện (đặt trong `i18n/vi.ts`)

Dùng chữ thường đầu câu, động từ chủ động; một hành động giữ nguyên tên suốt luồng (nút "Sao chép" thì toast "Đã sao chép"). Không dùng mũi tên trang trí sau chữ trên nút.

| Khóa | Nội dung |
|---|---|
| `composer.placeholder` | Nhập câu hỏi về văn bản pháp luật |
| `mode.qa` / `mode.search` | Hỏi đáp / Chỉ tìm điều luật |
| `sidebar.new` | Cuộc trò chuyện mới |
| `sidebar.search` | Tìm cuộc trò chuyện |
| `process.title` | Quá trình xử lý |
| `process.rewritten` | Câu hỏi được hiểu là |
| `sources.title` | Nguồn |
| `reject.text` | Không tìm thấy căn cứ trong các văn bản hiện có. Hãy nêu rõ tên luật, hoặc chuyển sang chế độ Chỉ tìm điều luật. |
| `banner.llmDown` | Mô hình ngôn ngữ chưa sẵn sàng. Đang dùng chế độ Chỉ tìm điều luật. |
| `banner.noIndex` | Chưa có chỉ mục. Chạy `make index` rồi tải lại trang. |
| `disclaimer` | Chỉ để tham khảo, không phải tư vấn pháp lý. Dữ liệu là bản chụp năm {year} và có thể đã thay đổi. |

### 9.8 Acceptance giao diện

- [ ] Mọi thành phần vuông góc (không có `border-radius` khác 0), kể cả avatar, chip, nút, thẻ, ô nhập, toast.
- [ ] Chỉ dùng các màu ở §9.1; phông DM Sans và Montserrat hiển thị đúng khi không có Internet (kiểm tra bằng cách chặn mạng).
- [ ] h1 màn hình chào đúng 50px/56px Montserrat; thân bài 14px DM Sans; mọi khoảng cách là bội của 4px.
- [ ] Không có cuộn ngang ở 360, 768, 1280px; thanh bên và drawer hoạt động ở cả ba cỡ.
- [ ] Lighthouse Accessibility từ 90 trở lên (hoặc axe không có lỗi nghiêm trọng).
- [ ] So sánh bằng mắt với ảnh chụp giao diện DeepSeek về cấu trúc (thanh bên, ô nhập lớn ở đáy, khối quá trình thu gọn); lưu 3 ảnh chụp màn hình (chào, đang chat, drawer nguồn) vào `reports/`.

---

## 10. Danh sách task

Mỗi task ghi: ưu tiên, tuần (ngày dự kiến), phụ thuộc, file chính, cách làm, *Acceptance*. Lịch tuần 2 rất chặt (T07 đến T14, gồm cả UI); nếu trễ, hoãn T13 sang đầu tuần 3 và dùng đêm để chạy index lớn và sinh hội thoại ở chế độ nền.

| Tuần | Task |
|---|---|
| 1 | T00 T01 T02 T03 T04 T05 T06 |
| 2 | T07 T08 T09 T10 T11 T12 T14 (và T13 nếu kịp) |
| 3 | T13 T15 T16 T17 T18 T19 T20 T21 |
| 4 | T22 T23 T24 T25 T26 |

### T00. Khởi tạo repo và nền Docker (P0, tuần 1 ngày 1)

- **File:** toàn bộ khung §3 (mỗi file rỗng có docstring một dòng nêu vai trò), `pyproject.toml`, `requirements/*`, `docker/*`, `docker-compose.yml`, `Makefile`, `.env.example`, `.gitignore`, `.dockerignore`, `src/legalrag/cli.py`.
- **Cách làm:**
  1. Tạo cây thư mục §3; `pyproject.toml` khai báo package `legalrag` (layout `src/`), cấu hình `ruff` (line-length 100) và `pytest` (`testpaths = tests`, marker `slow`).
  2. Viết `requirements/*.txt` theo §3; cài thử trong container rồi ghim phiên bản vào `requirements/lock.txt`.
  3. Viết `api.Dockerfile`, `web.Dockerfile` (tạm dùng trang tĩnh), `docker-compose.yml` theo §4. `.dockerignore` loại `data/`, `models/`, `index/`, `var/`, `.git`, `node_modules`, `.env`.
  4. `cli.py` bằng `typer` với đủ lệnh: `download-models`, `data`, `index`, `calibrate`, `eval-ret`, `chat-data`, `eval-gen`, `eval-conv`, `benchmark`; mỗi lệnh tạm in "chưa hiện thực" và thoát mã 2.
  5. `Makefile`: `build up down logs models data index calibrate eval-ret eval-gen eval-conv test lint clean`; `test` chạy `docker compose run --rm --entrypoint pytest tools -q`, `lint` chạy `ruff check` và `ruff format --check`.
- **Acceptance:**
  - [ ] `docker compose build` thành công; `docker compose run --rm tools --help` liệt kê các lệnh.
  - [ ] `make lint` và `make test` chạy được (test rỗng cũng được).
  - [ ] `.env.example` đủ biến dùng trong compose; không có bí mật trong repo.

### T01. Cấu hình, profile, tiện ích, cache (P0, tuần 1 ngày 1 đến 2; phụ thuộc T00)

- **File:** `config.py`, `utils/{io,text,seed,timing,device}.py`, `generation/cache.py`, `configs/*.yaml`.
- **Cách làm:**
  1. `config.py`: nạp YAML, gộp sâu theo thứ tự §5, nội suy `${VAR}` và `${VAR:-mặc định}` từ biến môi trường, kiểm tra khóa bắt buộc, trả dataclass `Settings` (bất biến). Hàm `dump(settings, path)` ghi cấu hình cuối cùng.
  2. `utils/text.py`: `normalize(text)` (NFC, gộp khoảng trắng), `word_tokenize(text)` (pyvi, import lười), `approx_tokens(text, chars_per_token)`.
  3. `utils/io.py`: đọc/ghi JSONL dạng luồng; `utils/seed.py`: `set_seed`; `utils/timing.py`: `Timer` dùng như context manager.
  4. `utils/device.py`: `resolve(settings)` trả `(device, dtype, batch_size)`; `auto` chọn `cuda` nếu `torch.cuda.is_available()` (ROCm cũng báo `cuda`), ngược lại `cpu`.
  5. `generation/cache.py`: dùng `diskcache.Cache`; khóa là sha256 của (model, messages, tham số); decorator `@cached(namespace)` tôn trọng `cache.enabled`; không cache lời gọi `stream=True`.
- **Acceptance:**
  - [ ] Test gộp cấu hình (profile ghi đè mặc định, env ghi đè profile, thiếu khóa thì báo lỗi rõ).
  - [ ] Test cache: lần hai trúng cache; đổi một tham số thì không trúng.

### T02. Tải model và đo tốc độ (P0, tuần 1 ngày 1 đến 2; phụ thuộc T00, T01)

- **File:** `scripts/download_models.py`, `scripts/benchmark_speed.py`, `docs/hardware_report.md`.
- **Cách làm:**
  1. `download_models.py` dùng `huggingface_hub`: GGUF Qwen2.5-1.5B và 3B Instruct Q4_K_M (repo và tên file là **CẦN XÁC MINH**, có thể file bị chia mảnh), `intfloat/multilingual-e5-small`, `BAAI/bge-reranker-v2-m3`. Tùy chọn `--only llm|embed|rerank`. Chạy lại không tải lại. In ra đường dẫn và kích thước.
  2. `benchmark_speed.py` đo: (a) embed 500 chunk, báo chunk/giây; (b) rerank 20 cặp, trung bình 10 lần; (c) LLM qua `/v1/chat/completions` với prompt khoảng 1500 token: thời gian token đầu (prefill) và token/giây (sinh); (d) tỉ lệ ký tự trên token thực tế (từ trường `usage`) để đề xuất `chars_per_token`.
  3. Ghi `docs/hardware_report.md` (CPU, số nhân, RAM, profile, kết quả) và **chốt**: `corpus_size` cho phát triển, model dùng khi phát triển, kích thước mẫu cho E3 và G.
- **Acceptance:**
  - [ ] `make models` tải đủ model vào `models/` và cache HF.
  - [ ] Báo cáo tốc độ có số thật và quyết định đã chốt.

### T03. Tải và chuẩn hóa dữ liệu (P0, tuần 1 ngày 2; phụ thuộc T01)

- **File:** `data/download.py`, `data/parse_corpus.py`, `notebooks/01_eda.ipynb`, `docs/data_card.md`, `data/sample`, `data/tiny`.
- **Nguồn:** `GreenNode/zalo-ai-legal-text-retrieval-vn` (định dạng MTEB/BEIR; thẻ dataset ghi giấy phép MIT, dữ liệu gốc thuộc cuộc thi Zalo AI Challenge 2021: ghi **cả hai nguồn** và kiểm tra điều khoản sử dụng cho mục đích học thuật trong `data_card.md`). Dùng các file `corpus.jsonl`, `queries.jsonl`, `qrels/train.jsonl`, `qrels/test.jsonl`. File Parquet chỉ có split test, không dùng. Dự phòng nếu nguồn biến mất: `nntoan209/ZaloLegal`.
- **Số liệu đã đo (dùng làm phép kiểm tra, sai lệch thì dừng và báo):**

| Hạng mục | Giá trị |
|---|---|
| Corpus | 61.425 dòng; mọi `_id` đúng dạng `law+article`; không trùng `_id` |
| Văn bản (mã thô) | 3.271; năm 1999 đến 2021 (không có văn bản sau 2021; tập trung 2013 đến 2020); 1 mã không có năm |
| Loại văn bản | khoảng 1.900 thông tư, 848 nghị định, 218 thông tư liên tịch, 199 quyết định, khoảng 94 luật/bộ luật (qh11 đến qh14) |
| Điều trùng nội dung | 1.272 bản dư **trước khi gộp** (xem bước 2) |
| `queries.jsonl` | 3.298 dòng, có lặp theo `_id` |
| qrels train | 2.505 dòng, 2.432 câu, 66 câu nhiều nhãn |
| qrels test | 793 dòng, 788 câu, 5 câu hai nhãn |
| Câu xuất hiện ở cả hai file | 24, nhãn **khác nhau** (thường là các điều liền kề) |
| Điều nhãn dùng chung train và test | 0 (nhưng 223 trong 285 luật của test cũng có câu hỏi ở train) |
| Câu chứa "phạt" | 669 trong 3.298 dòng |

- **Cách làm:**
  1. Tải bằng `huggingface_hub`, ghi checksum vào `data/raw/CHECKSUMS.txt`.
  2. **Chuẩn hóa khóa luật.** Corpus có cả `155/2020/nđ-cp` và `155/2020/nd-cp` (cùng 310 điều, cùng nội dung), trong khi qrels luôn dùng dạng `nđ`. Đặt `law_key = fold(law_id)`; với mỗi `(law_key, article_id)` giữ **một bản duy nhất**, ưu tiên bản có dạng xuất hiện trong qrels (`nđ`); lưu các id bị gộp vào `alias_ids`. Mọi chỉ số truy hồi tính trên khóa `(law_key, article_id)`.
  3. Sau khi gộp, đếm số điều còn trùng nội dung (hash văn bản đã chuẩn hóa). Đây là trùng thật giữa các văn bản khác nhau; giữ nguyên trong index nhưng khi chấm, mọi điều trong nhóm trùng nội dung với nhãn đều được coi là đúng (`equivalent_keys`).
  4. **Gộp nhãn theo câu hỏi:** hợp nhất qrels train và test theo `query-id` (24 câu trùng thì lấy hợp của hai tập nhãn, vì chúng là một câu có nhiều điều đúng bị chia hai file). Loại trùng `queries.jsonl` theo `_id`. Kết quả phải là **3.196 câu duy nhất** (2.432 + 788 − 24), mỗi câu có ít nhất một nhãn. Giữ `official_split` (`train`/`test`; 24 câu trùng gán `test`).
  5. Sinh `articles.jsonl` với `law_key`, `law_type`, `law_year`, `alias_ids` (§6.1); gắn `has_penalty_word` cho câu hỏi chứa "phạt" (không phân biệt hoa thường).
  6. `data/sample` (20 điều, 10 câu) và `data/tiny` (500 điều, 30 câu): sinh xác định (cùng seed cho cùng kết quả); `tiny` phải chứa đủ nhãn của 30 câu.
  7. `docs/data_card.md`: cấu trúc, bảng số liệu trên (kèm số sau khi gộp), nguồn, giấy phép, cảnh báo hiệu lực (§1.4).
- **Acceptance:**
  - [ ] `make data` (bước tải và chuẩn hóa) chạy từ đầu đến cuối.
  - [ ] Test: khóa `(law_key, article_id)` duy nhất; mọi nhãn tồn tại trong corpus sau khi gộp; đúng 3.196 câu duy nhất, không câu nào thiếu nhãn; số liệu bảng trên khớp (các số đo được), sai lệch thì in cảnh báo.
  - [ ] `data_card.md` ghi số điều trước và sau khi gộp, số nhóm trùng nội dung còn lại.

### T04. Chia tập, held-out, corpus con (P0, tuần 1 ngày 3; phụ thuộc T03)

- **File:** `data/split.py`, `data/subset.py`, `configs/default.yaml` (khóa `split.dev_size: 400`, `split.n_heldout_laws: 10`, `split.heldout_max_articles: 150`, `split.heldout_min_questions: 3`).
- **Nguyên tắc:** không huấn luyện model, nên chỉ cần dev để chỉnh tham số và test để báo cáo. Giữ **test chính thức** (788 câu) để so sánh được với tài liệu MTEB; train chính thức là kho để lấy dev, ví dụ few-shot và ghép hội thoại.
- **Thuật toán:**
  1. **Held-out laws:** chọn `n_heldout_laws` luật (theo `law_key`) trong số các luật **không có câu hỏi nào ở test chính thức**, có ít nhất 3 câu hỏi (ở train) và không quá 150 điều. Loại các luật này (kể cả `alias_ids`) khỏi **mọi** index. Câu hỏi mà mọi nhãn thuộc held-out vào `oos_questions.jsonl` (`kind: held_out_law`); câu có nhãn lẫn cả luật trong lẫn ngoài thì loại khỏi mọi tập. Chọn từ luật không có câu test để test chính thức giữ nguyên 788 câu.
  2. **Test** = 788 câu của test chính thức (nhãn đã hợp nhất ở T03).
  3. **Dev** = mẫu ngẫu nhiên `dev_size` (mặc định 400, theo seed) từ train chính thức còn lại (đã loại held-out và 24 câu trùng với test).
  4. **Pool** = phần train còn lại (khoảng 2.000 câu): dùng để lấy ví dụ few-shot, ghép hội thoại (T14) và phân tích lỗi; **không** dùng để chỉnh tham số.
  5. **Corpus con** (`tiny`/`small`/`medium`/`full`, lồng nhau, không bao giờ chứa held-out laws). `small` phải chứa toàn bộ điều của các luật có trong dev và test. **Đo kích thước tối thiểu thực tế trước khi chốt `small`:** test có 285 luật và một số luật rất lớn (hàng trăm điều), nên mức tối thiểu có thể đã vượt 5 nghìn điều. Ghi con số thật vào `splits.json` và `docs/decisions.md`, rồi đặt `small` = mức tối thiểu cộng khoảng 20 đến 30% luật nhiễu. `medium` khoảng 20 nghìn điều, `full` là toàn bộ trừ held-out. `tiny` (500 điều) chỉ dùng cho test đơn vị.
  6. 30 câu `off_topic` (viết tay hoặc sinh bằng LLM rồi duyệt) vào `oos_questions.jsonl`.
  7. `splits.json`: số lượng mỗi tập, danh sách held-out laws, hash, kích thước corpus tối thiểu của từng cỡ.
- **Acceptance:**
  - [ ] Test: không câu hỏi nào xuất hiện ở hai trong các tập dev, test, pool, oos; không held-out law nào (kể cả alias) có trong bất kỳ corpus con nào; mọi nhãn của dev và test có trong corpus `small`; chạy hai lần cho kết quả giống hệt.
  - [ ] Số câu của test là 788 (hoặc ghi lý do nếu khác).

### T05. Chunking (P0, tuần 1 ngày 4; phụ thuộc T03)

- **File:** `data/chunking.py`, `tests/backend/test_chunking.py`.
- **Ba chiến lược** (chọn bằng `retrieval.yaml: chunking.strategy`):
  1. `fixed`: khoảng 512 token xấp xỉ, chồng lấn 64, ưu tiên cắt ở ranh giới câu.
  2. `recursive`: tách lần lượt theo `"\n\n"`, `"\n"`, `". "`, `" "` đến khi chunk đủ nhỏ.
  3. `structure`: Điều ngắn (≤ `max_tokens`) giữ nguyên; Điều dài tách theo **khoản** (dòng bắt đầu `^\s*\d+\.\s`), khoản vẫn dài thì tách theo **điểm** (`^\s*[a-zđ]\)\s`); mỗi chunk bắt đầu bằng dòng "Điều {id}. {title}"; chunk nhỏ hơn `min_tokens` gộp với chunk kế tiếp.
- `parent_id = "{law_id}|{article_id}"`; `chunk_id = "{law_id}|{article_id}|{k}"`. Xuất `chunks_<strategy>.jsonl` cho `corpus_size` đang chọn.
- **Acceptance:**
  - [ ] Test: Điều ngắn giữ nguyên; Điều dài tách đúng ranh giới khoản và mỗi chunk có tiêu đề; nối các chunk (bỏ tiêu đề lặp) phủ toàn văn; `chunk_id` duy nhất; kết quả xác định.

### T06. Index, chỉ số truy hồi, run_experiment, E1 (P0, tuần 1 ngày 5 đến 6; phụ thuộc T01, T04, T05)

- **File:** `retrieval/{bm25,dense,index,retriever}.py`, `evaluation/{retrieval_metrics,run_experiment}.py`, `configs/experiments/e01_*.yaml`.
- **Cách làm:**
  1. `bm25.py`: tiền xử lý chữ thường, `word_tokenize` (pyvi), bỏ dấu câu; dùng `bm25s`, lưu `index/bm25/`. Hàm tách từ cho truy vấn **phải giống hệt** hàm cho văn bản.
  2. `dense.py`: `SentenceTransformer`, thêm tiền tố `query: ` và `passage: ` (e5), chuẩn hóa vector, `max_seq_length` và `batch_size` theo profile; cache embedding theo hash (model, text); `faiss.IndexFlatIP` lưu `index/faiss.index`.
  3. `index.py`: lệnh `index` dựng cả hai; ghi `index/manifest.json` (model, strategy, corpus_size, số chunk, hash cấu hình) và `chunk_meta.parquet`. API đối chiếu manifest khi nạp.
  4. `retriever.py` (bản đầu): BM25 hoặc dense riêng lẻ, gộp kết quả chunk về cấp Điều (điểm lớn nhất).
  5. `retrieval_metrics.py` (mọi chỉ số ở **cấp Điều**, tính trên khóa `(law_key, article_id)`; điều trong nhóm `equivalent_keys` của nhãn cũng được tính là đúng): Recall@k = |gold ∩ top-k| / |gold|, Hit@k, MRR (1/hạng của nhãn đúng đầu tiên), nDCG@10 nhị phân.
  6. `run_experiment.py`: tham số `--config`, `--split dev|test`, `--sample N`, `--resume`, `--final`; ghi `results/runs/<exp>/{metrics.json, predictions.jsonl, config.yaml, timing.json}`. **Chạy trên `test` chỉ khi có `--final`** (guard), để test chỉ dùng một lần cuối.
  7. E1: BM25 vs dense trên dev.
- **Acceptance:**
  - [ ] Test metrics với ví dụ nhỏ có đáp án tính tay.
  - [ ] `docker compose run --rm tools index` rồi `eval-ret` chạy hết trên `tiny` dưới 2 phút; chạy hai lần cho metrics giống hệt.
  - [ ] Bảng E1 đầu tiên ghi vào `docs/experiment_log.md`.

### T07. Hybrid, reranker, E2 và E3 (P0, tuần 2 ngày 1 đến 3; phụ thuộc T06)

- **File:** `retrieval/{hybrid,reranker,retriever}.py`, `configs/experiments/e02_*`, `e03_*`.
- **Cách làm:**
  1. `hybrid.py`: lấy top `k_each` (50) từ mỗi nhánh, hợp nhất bằng RRF `score(d) = Σ 1/(rrf_k + rank_i(d))`, `rrf_k = 60`; loại trùng chunk.
  2. `reranker.py`: `CrossEncoder` (`bge-reranker-v2-m3`, `max_length` 384); cặp `(query, f"{title}\n{text}")`; sigmoid đưa điểm về [0, 1]; chỉ chấm `rerank_top_n` ứng viên đầu; cache điểm theo (model, query, chunk_id); `batch_size` theo profile.
  3. `retriever.py` hoàn chỉnh: BM25 ‖ dense → RRF → (rerank) → gộp về cấp Điều. `Hit.text` là toàn văn Điều (việc cắt `max_chars_per_article` chỉ làm khi dựng prompt). Khi tắt rerank, điểm là RRF chuẩn hóa min-max và ngưỡng từ chối dùng `tau_no_rerank` riêng.
  4. E2: so sánh chunking (`fixed`, `recursive`, `structure`, `structure` + parent-document). E3: bật/tắt rerank; trên CPU chạy rerank trên mẫu 200 câu (`--sample 200`).
- **Acceptance:**
  - [ ] Test RRF với ví dụ tay; test rerank với model giả.
  - [ ] Bảng E1 đến E3 trong `experiment_log.md`; nếu hybrid không vượt nhánh tốt nhất thì ghi giải thích (không giấu).

### T08. LLM client và dịch vụ LLM (P0, tuần 2 ngày 3; phụ thuộc T01, T02)

- **File:** `generation/llm_client.py`, `tests/fixtures/fake_llm.py`, compose `llm-*`.
- **Cách làm:**
  1. `LLMClient` dùng SDK `openai` (hoặc `httpx`) với `base_url` từ cấu hình, `api_key="none"`. Hai API: `chat()` đồng bộ (cho CLI, đánh giá) và `achat_stream()` bất đồng bộ trả generator (cho API). JSON mode bằng `response_format={"type": "json_object"}`. Timeout: kết nối 5 giây, đọc 120 giây. Thử lại 2 lần với backoff khi lỗi kết nối. `health()` gọi `/health` hoặc `/v1/models`.
  2. Cache cho lời gọi không stream (T01). Không log nội dung prompt ở INFO.
  3. `GeminiClient` cùng giao diện (cho judge và M5): khóa từ `GEMINI_API_KEY`, giới hạn tốc độ đơn giản, thử lại khi bị giới hạn.
  4. `fake_llm.py`: ứng dụng FastAPI nhỏ mô phỏng `/v1/chat/completions` (cả stream và JSON mode) và `/health`, dùng cho test API.
  5. Chạy thử `llm-cpu` với GGUF 1.5B, rồi chạy `tools benchmark`.
- **Acceptance:**
  - [ ] Test với fake server: stream, JSON mode, timeout, retry, cache.
  - [ ] `curl` đến server LLM thật trả lời được; `tools benchmark` ghi số liệu.

### T09. Prompt, sinh câu trả lời, trích dẫn, ngưỡng từ chối (P0, tuần 2 ngày 4; phụ thuộc T07, T08)

- **File:** `prompts/answer_vi.txt`, `generation/{prompts,answer,citation}.py`, lệnh `calibrate`.
- **Cách làm:**
  1. **Prompt:** vai trò trợ lý tra cứu; chỉ dùng thông tin trong các nguồn đánh số; mỗi ý có `[n]`; nếu không đủ căn cứ thì chỉ trả đúng mã `KHONG_DU_CAN_CU` (để code nhận ra); không tự nêu mức phạt hay số liệu ngoài nguồn; trả lời ngắn (khoảng 150 từ trở xuống) bằng tiếng Việt. Nguồn đưa vào dạng `[1] Điều 12 (law_id): <văn bản đã cắt>`.
  2. `build_answer_prompt` áp ngân sách token (`fit_to_budget`): giữ theo thứ tự ưu tiên system, câu hỏi, nguồn 1..k, tóm tắt, các lượt gần; cắt tóm tắt rồi lượt cũ trước khi cắt nguồn.
  3. `extract_citations`: regex `\[(\d+)\]`, giữ `n` hợp lệ (1..số nguồn), loại trùng theo thứ tự xuất hiện; trả riêng `invalid_citations`.
  4. `answer()` (generator): nếu điểm top-1 dưới `τ` thì từ chối không gọi LLM; ngược lại stream LLM; nhận `KHONG_DU_CAN_CU` thì đánh dấu `rejected`; xong thì xác thực trích dẫn, nếu không có trích dẫn hợp lệ nào thì gắn `no_citation` vào trace.
  5. **Hiệu chuẩn `τ`** (`tools calibrate`): chạy retriever (không LLM) trên dev (có thể trả lời) và oos (`held_out_law` + `off_topic`); lấy điểm top-1; quét `τ` từ 0 đến 1 bước 0,01; chọn `τ` tối đa hóa F1 của phân loại "nên trả lời" so với "nên từ chối", với ràng buộc recall của nhóm có thể trả lời từ 0,9 trở lên (không đạt thì lấy `τ` cao nhất thỏa ràng buộc và cảnh báo). Ghi `index/calibration.json` kèm hash cấu hình; cảnh báo khi cấu hình retrieval khác lúc hiệu chuẩn. Làm riêng cho `tau_no_rerank`.
- **Acceptance:**
  - [ ] Test: trích dẫn có `[0]`, `[9]`, lặp; vừa ngân sách; từ chối hoạt động với LLM giả.
  - [ ] `calibration.json` có `τ` và chỉ số trên dev.

### T10. API v1: một lượt và lưu hội thoại (P0, tuần 2 ngày 4 đến 5; phụ thuộc T08, T09)

- **File:** `api/*`.
- **Cách làm:**
  1. `main.py`: lifespan kiểm tra `index/manifest.json`, nạp `Retriever` (embedding, FAISS, BM25, reranker nếu bật) trong threadpool, đặt trạng thái `loading/loaded/error` cho `/health`. Thiếu index thì app vẫn chạy với `index: missing`.
  2. `deps.py`: singleton `Retriever`, `Pipeline`, `Repository`; `asyncio.Semaphore(MAX_CONCURRENT_GENERATIONS)`.
  3. `db.py` và `repository.py`: DDL §6.2; dùng `sqlite3` chạy trong threadpool, mỗi thao tác một kết nối (WAL); các hàm tạo, liệt kê, lấy, đổi tên, xóa hội thoại; thêm tin nhắn (tăng `seq`); cập nhật trạng thái; đặt phản hồi.
  4. Routes `system.py` (`/health`, `/config`), `conversations.py`, `search.py`, `feedback.py`, `chat.py` theo §7.
  5. `chat.py`: kiểm tra đầu vào; nạp hội thoại; chạy pipeline (bản v1: truy hồi rồi sinh, không analyzer); biến sự kiện thành SSE bằng `EventSourceResponse`; theo dõi ngắt kết nối và lưu `truncated`; lưu tin nhắn khi `final`.
  6. `sse.py`: `format_event(name, data)`; nhịp tim `: ping` mỗi 15 giây.
  7. Xử lý lỗi chung trả `{error}`, không lộ stack trace; log theo quy ước §0.8.
- **Acceptance:**
  - [ ] Tests (`httpx.AsyncClient`, LLM giả, index nhỏ): health, CRUD, thứ tự sự kiện `chat`, ngắt kết nối lưu `truncated`, LLM down thì `notice` và chuyển `search`, kiểm tra đầu vào (rỗng, quá dài, `options` ngoài biên), phản hồi.
  - [ ] `curl -N` thấy luồng sự kiện đúng thứ tự.

### T11. Web: khung dự án và hệ thiết kế (P0, tuần 2 ngày 5; phụ thuộc T00)

- **File:** `web/*`, `styles/*`, `i18n/vi.ts`, khung bố cục.
- **Cách làm:**
  1. Vite + React 18 + TypeScript (strict). `main.tsx` import `@fontsource-variable/dm-sans`, `@fontsource-variable/montserrat`, `tokens.css`, `base.css`.
  2. Bố cục ba cột (`Sidebar`, `ChatView`, ngăn nguồn) theo §9.4; store Zustand; `api/client.ts` (bọc `fetch`, chuẩn hóa lỗi), `api/types.ts` đồng bộ §7.
  3. `api/sse.ts`: parser SSE từ `ReadableStream` (tách theo dòng trống, đọc `event:` và `data:`, bỏ dòng chú thích, hỗ trợ `AbortSignal`); dùng `TextDecoder` với `stream: true` để không vỡ ký tự tiếng Việt bị cắt giữa chừng.
  4. Hoàn thiện `web.Dockerfile` và nginx (§4.4).
- **Acceptance:**
  - [ ] Test Vitest cho parser SSE: mảnh bị cắt giữa sự kiện, nhiều sự kiện trong một mảnh, UTF-8 bị cắt giữa ký tự.
  - [ ] Khung hiển thị đúng token (kiểm tra bằng devtools: phông, màu, cỡ 14px, `border-radius: 0`); phông tải được khi chặn mạng.

### T12. UI chat v1 (P0, tuần 2 ngày 6 đến 7; phụ thuộc T10, T11) — mốc v1

- **File:** `components/{Composer,MessageList,UserMessage,AssistantMessage,Markdown,CitationChip,SourcesDrawer,WelcomeScreen,DisclaimerBar}`, `hooks/{useChatStream,useAutoScroll}`, `utils/citations.ts`.
- **Cách làm:**
  1. `useChatStream`: gửi `POST /api/chat`, cập nhật store theo từng sự kiện (`meta` tạo hai tin; `token` nối chữ; `sources`; `final`); hủy bằng `AbortController`; lỗi thì hiện tin lỗi tại chỗ kèm "Thử lại".
  2. `Markdown`: `react-markdown` + `remark-gfm`, không cho HTML thô; bước tiền xử lý thay `[n]` hợp lệ bằng liên kết nội bộ `cite:n` hiển thị thành `CitationChip` (không thay trong khối mã); `[n]` không hợp lệ bị bỏ.
  3. `SourcesDrawer`, `Composer`, `WelcomeScreen` (gợi ý lấy từ `/api/config`), `DisclaimerBar` theo §9.5.
  4. `useAutoScroll`: bám đáy khi đang sinh, dừng khi người dùng cuộn lên.
- **Acceptance:**
  - [ ] Test `citations.ts` (thay đúng, bỏ `[n]` ngoài biên, không thay trong mã), `Composer` (Enter gửi, Shift+Enter xuống dòng), Markdown không thực thi `<script>`.
  - [ ] F01, F04, F10 (cơ bản), F14 đạt trên Docker. **Demo một lượt hoàn chỉnh (mốc v1).**

### T13. Thanh bên lịch sử (P0, tuần 2 ngày 7 hoặc tuần 3 ngày 1; phụ thuộc T10, T11)

- **File:** `components/{Sidebar,ConversationList}`, `hooks/useConversations`.
- **Cách làm:** lấy danh sách; hàm thuần `groupByDate(items, now)` (có test) nhóm thành "Hôm nay", "7 ngày qua", "Cũ hơn"; lọc theo tiêu đề phía client; đổi tên tại chỗ; xóa có hộp xác nhận; tạo mới; chọn hội thoại thì nạp tin nhắn và khôi phục nguồn; cập nhật tiêu đề sau tin đầu; điều hướng bằng bàn phím; chấm trạng thái từ `/api/health` (thăm dò 30 giây).
- **Acceptance:** F09 đạt; banner trạng thái của F13 hoạt động.

### T14. Sinh hội thoại ứng viên (P0, tuần 2 ngày 6, chạy nền; phụ thuộc T04, T08)

- **File:** `data/make_conversations.py`, `prompts/gen_followup_vi.txt`, `docs/annotation_guideline.md`, lệnh `chat-data`.
- **Cách làm:**
  1. Ghép cặp câu hỏi cùng `law_key`. Hội thoại **test** lấy từ test chính thức (113 luật có từ 2 câu hỏi trở lên, trong đó 55 luật có từ 3 câu); hội thoại **dev** lấy từ dev và pool (402 luật có từ 2 câu ở train, 265 luật có từ 3 câu), nên đủ để dựng hơn 60 hội thoại ứng viên. Hai câu cùng luật nhưng thường khác điều, nên `gold_articles` lượt 2 là nhãn của câu thứ hai. Lượt 1 là câu gốc. Lượt 2: LLM viết lại câu thứ hai thành dạng nối tiếp (lược chủ ngữ hoặc dùng đại từ) bằng prompt few-shot, trả JSON `{follow_up}`. `gold_articles` của lượt 2 lấy từ nhãn của câu thứ hai; `gold_standalone` là câu thứ hai nguyên bản.
  2. Các kiểu khác: `topic_switch` (hai luật khác nhau), `ambiguous` (LLM sinh câu quá chung từ câu gốc), `out_of_scope` (từ `oos_questions`), `meta` (mẫu cố định "Điều đó nằm ở đâu?"). Tỉ lệ gợi ý 40/15/15/15/15; 3 đến 5 lượt mỗi hội thoại; mỗi hội thoại có ít nhất một `follow_up` thực sự phụ thuộc ngữ cảnh.
  3. Chỉ dùng model local; không gọi Gemini hoặc API inference bên ngoài. Cache và seed cố định. Xuất `conversations_raw.jsonl`.
  4. Viết `annotation_guideline.md`: khi nào giữ, sửa, bỏ; điều kiện để câu được coi là nối tiếp thật; không đưa thông tin cá nhân.
- **Acceptance:**
  - [ ] Có ít nhất 60 hội thoại ứng viên để chọn ra 30 đến 40 hội thoại.

### T15. Session và bộ nhớ hội thoại (P0, tuần 3 ngày 1; phụ thuộc T09)

- **File:** `chat/{session,memory}.py`, `prompts/summarize_vi.txt`, `tests/backend/test_session.py`.
- **Cách làm:**
  1. `Session`: `turns` (user, assistant, loại route), `summary`, `cited`; `from_db()` và `to_state()`.
  2. `memory.recent_turns(n)` (sliding window); `maybe_summarize()` chạy khi `len(turns) % summarize_every == 0`: gọi LLM với `summarize_vi.txt`. **Chỉ tóm tắt ý định và chủ đề người dùng đã hỏi, không chép nội dung điều luật.** Độ dài tối đa 120 từ; lỗi thì giữ tóm tắt cũ.
  3. Dùng chung `fit_to_budget` với T09.
- **Acceptance:**
  - [ ] Test: cửa sổ giữ đúng n lượt; tóm tắt kích hoạt đúng lúc; lỗi LLM không làm hỏng state; kiểm tra heuristic cảnh báo khi tóm tắt chứa số điều luật.

### T16. Analyzer và pipeline đa lượt (P0, tuần 3 ngày 2 đến 3; phụ thuộc T15, T09)

- **File:** `prompts/analyzer_vi.txt`, `chat/{analyzer,pipeline,events}.py`.
- **Cách làm:**
  1. **Prompt analyzer:** mô tả 5 loại lượt (`phap_ly`, `chao_hoi`, `ngoai_pham_vi`, `lam_ro`, `meta`); quy tắc viết lại (giữ thuật ngữ, thêm chủ ngữ hoặc đối tượng lấy từ lịch sử, không thêm thông tin mới); 4 đến 6 ví dụ few-shot tiếng Việt (nối tiếp, đổi chủ đề, mơ hồ, meta, chào hỏi, ngoài phạm vi); đầu ra JSON `{loai, cau_hoi_doc_lap, cau_hoi_lam_ro}`. Lịch sử đưa vào gồm tóm tắt và 2 lượt gần nhất (câu trả lời cắt còn 200 ký tự).
  2. `Analyzer.run`: ở lượt đầu và câu không phải chào hỏi thì bỏ qua analyzer nếu `skip_on_first_turn`; chào hỏi nhận bằng luật đơn giản (regex "xin chào|chào|cảm ơn|…"). Gọi LLM ở chế độ JSON, kiểm tra bằng pydantic, thử lại tối đa 2 lần; thất bại thì `Route(phap_ly, standalone_q=câu gốc, fallback=True)`.
  3. `Pipeline.respond` (generator) theo §2 và §7.3: `chao_hoi` trả câu chào cố định; `ngoai_pham_vi` từ chối lịch sự; `lam_ro` trả `clarify_q` (tối đa một lần liên tiếp); `meta` đọc `session.cited` và phát lại nguồn; `phap_ly` truy hồi, (rerank), ngưỡng, sinh. Mỗi sự kiện kèm thời gian; tổng hợp `trace`. Chế độ `search` bỏ bước sinh.
- **Acceptance:**
  - [ ] Tests với LLM giả: từng loại route; fallback khi JSON sai; đổi chủ đề không kéo theo ngữ cảnh cũ; làm rõ không lặp liên tiếp.
  - [ ] Pipeline chạy đúng trên 10 hội thoại mẫu từ `data/sample`.

### T17. Tích hợp đa lượt vào API và UI (P0, tuần 3 ngày 3 đến 4; phụ thuộc T13, T16) — mốc v2

- **API:** `chat.py` dựng `Session` từ DB, truyền cho `Pipeline`, lưu `route`, `sources`, `trace`, `summary`, `cited` sau mỗi lượt.
- **UI:** `ProcessPanel` (F02), dòng "Câu hỏi được hiểu là" (F03), kiểu hiển thị tin nhắn từ chối (F06), làm rõ (F07), meta (F08).
- **Acceptance:** F02, F03, F06, F07, F08 đạt trên Docker. **Demo nhiều lượt hoàn chỉnh (mốc v2).**

### T18. Công cụ duyệt hội thoại và hoàn thiện bộ test (P0, tuần 3 ngày 4 đến 5; phụ thuộc T14)

- **File:** `scripts/review_conversations.py`.
- **Cách làm:** CLI tương tác hiển thị từng lượt (câu, loại, `gold_standalone`, `gold_articles` kèm đoạn trích điều); phím `a` chấp nhận, `e` sửa, `d` bỏ cả hội thoại, `s` bỏ qua, `q` lưu và thoát; tự lưu tiến độ, mở lại thì tiếp tục; xuất `conversations.jsonl`; chia 10 hội thoại dev, phần còn lại test (theo hash `conv_id`); in phân bố loại lượt.
- **Acceptance:** 30 đến 40 hội thoại đã duyệt (khoảng 120 đến 150 lượt), phân bố loại lượt gần tỉ lệ mục tiêu.

### T19. Chỉ số hội thoại và M1 đến M5 (P0, tuần 3 ngày 5 đến 6; phụ thuộc T16, T18)

- **File:** `evaluation/conversation_metrics.py`, `configs/experiments/m01..m05`.
- **Cách làm:** ở chế độ **chỉ truy hồi**, với mỗi lượt tính câu truy vấn theo cấu hình: M1 câu gốc; M2 nối toàn bộ lịch sử câu hỏi người dùng với câu hiện tại; M3 viết lại bằng model local (1.5B và 3B); M4 viết lại cộng "sticky" (đưa các điều đã trích lượt trước vào tập ứng viên rerank); M5 viết lại bằng Gemini (cận trên). Chỉ số: Recall@5 theo loại lượt (đầu, nối tiếp, đổi chủ đề), rewrite success (judge so với `gold_standalone`, hoặc Recall@5 sau viết lại), turn-type accuracy, conversation success (mọi lượt đạt), độ trễ analyzer. Dùng cache và `--resume`.
- **Acceptance:** bảng M1 đến M5 kèm khoảng tin cậy; lượt nối tiếp được tách riêng khỏi lượt đầu.

### T20. UI nâng cao (P1, tuần 3 ngày 6 đến 7; phụ thuộc T17)

- F05 chuyển chế độ và thẻ kết quả tìm kiếm; F11 dừng, sinh lại, sao chép, phản hồi; F12 `SettingsDrawer` và `TraceDrawer`; F13 đủ bảng suy giảm; F16 phím tắt.
- **Acceptance:** các Acceptance của F05, F11, F12, F13, F16.

### T21. Đáp ứng, trợ năng, hoàn thiện (P1, tuần 3 ngày 7 đến tuần 4 ngày 1; phụ thuộc T20)

- Ba cỡ màn hình (360, 768, 1280px); vòng focus; `aria`; `prefers-reduced-motion`; skeleton và trạng thái rỗng; kiểm tra tương phản (ghi lại ở `decisions.md`); chạy axe hoặc Lighthouse và sửa lỗi nghiêm trọng.
- **Acceptance:** §9.8 đạt trọn vẹn.

### T22. Đánh giá sinh G1 đến G3 và judge (P0, tuần 4 ngày 1 đến 2; phụ thuộc T19)

- **File:** `evaluation/{generation_metrics,judge}.py`, `prompts/judge_vi.txt`, `configs/experiments/g01..g03`.
- **Cách làm:** mẫu 100 câu (theo seed) cộng 30 câu oos. Chỉ số tự động: citation validity (n thuộc nguồn), citation precision (điều trích thuộc nhãn đúng), precision và recall của từ chối. Judge: prompt tiếng Việt cố định, đầu ra JSON `{faithful, correct, reason}`; chạy bằng Gemini hoặc model 7B trên Kaggle; **hiệu chuẩn bằng 20 mẫu duyệt tay** và báo cáo độ đồng thuận (% hoặc kappa). G1: prompt thường và prompt ràng buộc cộng trích dẫn; G2: 1.5B và 3B; G3: bật/tắt ngưỡng từ chối. Chạy qua đêm với `--resume`.
- **Acceptance:** bảng G1 đến G3; độ đồng thuận của judge có trong kết quả.

### T23. Chạy GPU hoặc corpus đầy đủ (P2, tuần 4 ngày 2; phụ thuộc T22)

- Một lượt Kaggle hoặc GPU cục bộ: index `full`, chạy lại cấu hình tốt nhất, (tùy chọn) E4 (so sánh embedding) và G2 nếu CPU quá chậm. Ghi rõ profile trên từng bảng.

### T24. Phân tích lỗi và thống kê (P0, tuần 4 ngày 3 đến 4; phụ thuộc T22)

- **File:** `evaluation/{stats,report}.py`, `notebooks/02_error_analysis.ipynb`.
- **Cách làm:** bootstrap 1000 lần cho Recall@k và rewrite success, báo khoảng tin cậy 95% cho các so sánh chính; phân loại lỗi ít nhất 30 mẫu vào 5 nhóm (không truy hồi được, truy hồi đúng nhưng sinh sai, trích dẫn sai, viết lại sai, từ chối sai) kèm ví dụ; `report.py` xuất CSV, Markdown, PNG vào `results/tables`, `results/figures`.
- **Acceptance:** tất cả bảng và hình trong báo cáo sinh được bằng một lệnh.

### T25. Kiểm thử đầu-cuối, README, demo (P0, tuần 4 ngày 5 đến 6)

- `scripts/smoke.sh`: `docker compose up -d`, chờ healthy, gọi `/api/search` và `/api/chat`, kiểm tra có sự kiện `final`.
- `docs/demo_script.md` (5 phút): chế độ tìm kiếm, hỏi đáp, câu nối tiếp, đổi chủ đề, từ chối, bật/tắt rerank, mở Trace.
- README đầy đủ; 3 ảnh chụp màn hình vào `reports/`; video 2 đến 3 phút.

### T26. Kiểm tra bản phát hành từ repo sạch (P0, tuần 4 ngày 6 đến 7)

- Clone mới, `cp .env.example .env`, làm theo README **chỉ bằng lệnh trong README**; ghi và sửa lỗi; chạy checklist §4.8, §9.8, §11.2; gắn tag `v1.0`.
- Cung cấp cho báo cáo: bảng, hình, số liệu, bố cục chương (1 Giới thiệu và RQ, 2 Cơ sở lý thuyết, 3 Dữ liệu, 4 Phương pháp, 5 Thực nghiệm E/G/M, 6 Phân tích lỗi, 7 Hạn chế và lưu ý pháp lý, 8 Kết luận).

---

## 11. Kiểm thử, hoàn thành và cắt phạm vi

### 11.1 Chiến lược kiểm thử

- **Backend:** `pytest` trong container. Test đơn vị cho mọi hàm thuần (chunking, metrics, RRF, citation, budget, cache, config). Test API dùng `httpx.AsyncClient`, LLM giả (`fake_llm.py`) và index nhỏ từ `data/tiny`. Test cần model thật gắn marker `slow`, không chạy mặc định.
- **Frontend:** Vitest + Testing Library cho parser SSE, `citations.ts`, `groupByDate`, `Composer`, `Markdown`.
- **Đầu-cuối:** `scripts/smoke.sh` và checklist thủ công trong `docs/demo_script.md`.
- Test không bao giờ gọi API ngoài (Gemini) hay cần Internet.

### 11.2 Định nghĩa hoàn thành (toàn dự án)

- [ ] `docker compose up` từ repo sạch ra giao diện chạy được theo README (T26).
- [ ] Các tính năng P0 F01 đến F06, F09, F10, F13, F14 đạt Acceptance.
- [ ] Bảng E1 đến E3, M1 đến M5, G1 đến G3 có số liệu thật, kèm profile và cỡ mẫu.
- [ ] `make lint` và `make test` xanh.
- [ ] Không có bí mật hay dữ liệu bản quyền trong repo; cảnh báo pháp lý hiện ở giao diện và báo cáo.
- [ ] `docs/decisions.md` ghi mọi điểm CẦN XÁC MINH đã được kiểm tra.

### 11.3 Thứ tự cắt phạm vi khi trễ

1. T23 và E4.
2. F15 và lọc hội thoại không dấu.
3. Phần `TraceDrawer` của F12 (giữ `SettingsDrawer`).
4. Phần Lighthouse của T21 (giữ kiểm tra bàn phím và responsive).
5. F07 và F08: giữ route nhưng trả câu cố định, bỏ logic nâng cao.
6. M4 (sticky).

**Không cắt:** T00 đến T10, T12, T13, T16, T17, T19, T22, T24, T26.

### 11.4 Lát cắt tối thiểu (nếu chỉ còn một tuần)

Docker + dữ liệu `small` + hybrid/rerank (T00 đến T07), LLM và sinh có trích dẫn (T08, T09), API và UI chat một lượt (T10, T12), từ chối theo ngưỡng. Phần nhiều lượt chỉ làm analyzer và M1/M3 trên 20 hội thoại.

### 11.5 Rủi ro và cách xử lý

| Rủi ro | Cách xử lý |
|---|---|
| Cấu trúc file Zalo khác dự kiến | T03 in cấu trúc thật, viết adapter, cập nhật §6.1 |
| Image llama.cpp thiếu `curl` hoặc không hỗ trợ GPU của bạn | Bỏ healthcheck và dựa vào retry của `api`; thử `vulkan`, hoặc chạy server trên host (`external`) |
| Embed hoặc rerank quá chậm trên CPU | Thang `corpus_size`, rerank top-10 trên mẫu 200, cache điểm, chạy qua đêm |
| Model nhỏ bịa điều luật | Prompt ràng buộc, xác thực trích dẫn, ngưỡng từ chối, hiển thị nguồn |
| JSON của analyzer sai | Retry 2 lần rồi fallback câu gốc; ghi `fallback` vào trace để đo |
| SSE bị nginx đệm | `proxy_buffering off`, `X-Accel-Buffering: no`, nhịp tim `: ping` |
| Dữ liệu cũ so với luật hiện hành | Cảnh báo và nhãn năm bản chụp; không để mức phạt trong gợi ý; nêu ở phần hạn chế |
| Quá tải tuần 2 | Hoãn T13 sang tuần 3, dùng đêm cho tác vụ nền, áp dụng §11.3 |
| Corpus có cùng một luật dưới hai cách viết (`nđ` và `nd`) | Chuẩn hóa `law_key`, gộp bản trùng, chấm trên khóa chuẩn hóa (T03); held-out phải loại cả bản alias |
| 24 câu hỏi có nhãn chia ở cả train và test | Hợp nhất nhãn theo `query-id` trước khi chia tập (T03) |
| Nhãn trỏ tới văn bản đã hết hiệu lực | Đã chấp nhận (§1.4); gắn cờ `has_penalty_word`, báo cáo riêng, cảnh báo ở giao diện |
| `small` lớn hơn dự kiến vì test có 285 luật, một số luật rất lớn | Đo kích thước tối thiểu trước khi chốt (T04); chạy index `medium` qua đêm |

---

## 12. Nhật ký thay đổi plan

- **07/12/2026:** cập nhật theo dữ liệu thật của `GreenNode/zalo-ai-legal-text-retrieval-vn`: cấu trúc `_id` đã xác nhận (§6.1), chuẩn hóa `law_key` và gộp bản trùng (T03), chia tập theo test chính thức và dev 400 câu (T04), ghép hội thoại theo `law_key` (T14), quyết định chấp nhận dữ liệu cũ (§1.4), chỉ số tính trên khóa chuẩn hóa (T06), thêm nhãn năm ban hành vào thẻ nguồn (F04, §9.5) và `snapshot_year = 2021` (F14).
- **07/12/2026 (bản 1 tuần):** `plan_1week.md` §2.2.1 ghi đè §4.2 của file này: bỏ volume `hf_cache`, mọi model nằm trong `models/` trên máy chủ (bind mount), cấu hình dùng đường dẫn cục bộ, `api` chạy với `HF_HUB_OFFLINE=1`.
- **07/12/2026 (Windows gốc):** `plan_1week.md` §2.5 ghi đè giả định bash của file này: không dùng `make` và script `.sh` (dùng `python tasks.py <mục tiêu>` và script Python), SQLite dùng named volume, công cụ duyệt dùng `input()`, thêm `.gitattributes` (LF). Mọi chỗ ghi `make X` trong file này đọc là `python tasks.py X`.