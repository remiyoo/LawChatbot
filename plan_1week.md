# plan_1week.md: kế hoạch 7 ngày cho agent (phương án A, không dùng Gemini)

Đồ án: **Trợ lý hỏi đáp pháp luật tiếng Việt**: RAG một lượt kèm đa lượt thu gọn, giao diện chat kiểu DeepSeek, chạy bằng Docker trên CPU. Cập nhật 07/12/2026.

> **Quan hệ với `plan.md`.** `plan.md` là bản đặc tả đầy đủ 4 tuần; file này là **bản thực thi 1 tuần** và **luôn thắng khi hai file mâu thuẫn**. Phạm vi và ưu tiên do file này quyết định. Với mỗi task, đọc mục tương ứng trong `plan.md` (ghi ở cột "Chi tiết") để lấy thuật toán, hợp đồng dữ liệu và đặc tả giao diện, rồi áp dụng các chỗ ghi đè trong file này. Không làm thêm thứ gì nằm ở nhóm "Bỏ" (§1.2).

---

## 0. Quy ước làm việc

1. Làm theo thứ tự task ở §5. Mỗi task có *Acceptance*; chưa đạt thì không sang task phụ thuộc. Cuối mỗi ngày, in tóm tắt kết quả và **dừng ở các mốc đánh dấu "DỪNG"** để chủ đồ án kiểm tra.
2. Sau mỗi task: `python tasks.py lint`, `python tasks.py test`, ghi số liệu vào `docs/experiment_log.md`, commit dạng `T07: add RRF hybrid retrieval`.
3. **Không đoán.** Mọi điểm "CẦN XÁC MINH" (tên file GGUF, tag Docker image, tên package, tên tham số CLI) phải kiểm tra thật rồi ghi vào `docs/decisions.md` (ngày, nguồn, kết luận).
4. **Runtime và thực nghiệm RAG phải offline.** Cho phép Internet trong quá trình chuẩn bị môi trường, cài dependencies, tải Docker base images, build và tra cứu tài liệu kỹ thuật; chỉ tải tài nguyên phục vụ kiến trúc đã phê duyệt. Ngoại lệ hẹp được chủ đồ án duyệt: ChatGPT GPT-6.2 chỉ dùng ở giai đoạn chuẩn bị dataset ứng viên T14; không dùng API LLM ngoài trong runtime hay thực nghiệm chatbot. Chỉ gửi câu hỏi nguồn đã được duyệt cho việc chuẩn bị T14, không gửi lịch sử hội thoại thật hoặc dữ liệu người dùng. Khi dataset đã có, không gọi model local hoặc API LLM trong lượt tích hợp/duyệt này. Không tải model hoặc dataset mới khi chưa được duyệt. Giữ `HF_HUB_OFFLINE=1` và `TRANSFORMERS_OFFLINE=1` lúc chạy. Không có biến `GEMINI_API_KEY` trong repo, `.env.example`, compose hay mã.
5. Không commit: `data/` (trừ `data/sample`, `data/tiny`), `models/`, `index/`, `.cache/`, `var/`, `.env`, `results/runs/` lớn.
6. Không hardcode đường dẫn, ngưỡng, tên model; tất cả đi qua cấu hình và biến môi trường.
7. **Mọi con số trong báo cáo sinh từ `results/`.** Không tự điền, không làm tròn thành số đẹp. Số quá đẹp hoặc quá tệ thì kiểm tra lại trước khi báo cáo.
8. Chuỗi giao diện bằng tiếng Việt nằm trong `web/src/i18n/vi.ts`; mã và tên file bằng tiếng Anh. Log không ghi nội dung câu hỏi ở mức INFO.
9. Seed cố định 42; `temperature: 0` khi đánh giá; ghim phiên bản thư viện sau khi cài thành công.
10. **Mượn mã từ repo khác** chỉ khi giấy phép cho phép (MIT, Apache-2.0); ghi vào `docs/third_party.md` (repo, commit, giấy phép, file đã mượn). Repo không có giấy phép thì chỉ đọc ý tưởng.
11. **Môi trường là Windows gốc (Docker Desktop và Anaconda, không dùng WSL).** Đọc §2.5 trước khi viết bất kỳ lệnh hay script nào. Không dùng `make`, bash, heredoc, `export`, `$(...)`; dùng `docker compose` trực tiếp hoặc `python tasks.py <mục tiêu>`.

---

## 1. Phạm vi

### 1.1 Mục tiêu và câu hỏi nghiên cứu

Chatbot hỏi đáp văn bản pháp luật tiếng Việt: truy hồi điều luật, sinh câu trả lời có trích dẫn bằng model nhỏ chạy cục bộ, từ chối khi không có căn cứ, hiểu câu hỏi nối tiếp.

- **RQ1:** hybrid search, reranking và chunking theo Điều/Khoản cải thiện truy hồi bao nhiêu so với BM25 hoặc dense thuần?
- **RQ2:** model 1.5B và 3B có trả lời bám nguồn, trích dẫn đúng và từ chối đúng không?
- **RQ3:** viết lại câu hỏi bằng model nhỏ giúp truy hồi câu nối tiếp tốt đến đâu so với câu gốc và việc nối lịch sử, và còn cách "câu độc lập chuẩn" bao xa?

### 1.2 Giữ, rút gọn, bỏ

| Nhóm | Nội dung |
|---|---|
| **Giữ** | Docker (profile `cpu`, `external`); chuẩn hóa dữ liệu và gộp nhãn; chunking; BM25, dense, hybrid RRF, reranker; ngưỡng từ chối; sinh câu trả lời có trích dẫn; API FastAPI và giao diện chat (streaming, nguồn, màn hình chào, cảnh báo dữ liệu, lịch sử hội thoại cơ bản); E1 đến E3 |
| **Rút gọn** | Chunking chỉ `fixed` và `structure`; corpus chỉ `tiny` và `small`; dev 200 câu, test 300 câu; đa lượt chỉ gồm analyzer (3 loại lượt), viết lại câu hỏi và cửa sổ trượt 3 lượt (không tóm tắt cuốn chiếu); khoảng 20 hội thoại; M1 đến M4 và "oracle" ở chế độ chỉ truy hồi; đánh giá sinh trên 50 câu bằng chỉ số tự động cộng **duyệt tay 30 mẫu** thay judge LLM |
| **Bỏ** | Gemini và API LLM ngoài trong runtime/thực nghiệm (ngoại lệ chuẩn bị dataset T14 tại §3.4); Kaggle, GPU, profile `nvidia`/`rocm`/`vulkan`; E4; tóm tắt hội thoại (`memory.py`); route `lam_ro` và `meta` (F07, F08); `SettingsDrawer`, `TraceDrawer` (F12); xuất Markdown (F15); phản hồi và sinh lại; judge LLM; bootstrap CI; Lighthouse; test đầu-cuối tự động |

### 1.3 Giới hạn sử dụng LLM ngoài

| Việc trước đây dùng Gemini | Thay bằng |
|---|---|
| Sinh câu hỏi nối tiếp cho bộ hội thoại | Ngoại lệ T14: ChatGPT GPT-6.2 ở giai đoạn chuẩn bị dataset, sau đó qua bộ lọc và **duyệt tay** (§3.4). Không gọi API trong runtime/thực nghiệm; giữ generator local để tái sử dụng khi được duyệt. |
| Judge LLM chấm đúng/bám nguồn | **Duyệt tay 30 mẫu** bằng `scripts/review_answers.py`; chỉ số tự động (trích dẫn, từ chối) |
| Mốc cận trên M5 (viết lại bằng Gemini) | **Oracle:** dùng chính `gold_standalone` làm truy vấn (không tốn lệnh gọi, cho cận trên thật) |
| Sinh 30 câu `off_topic` | Viết tay hoặc sinh bằng model local rồi chủ đồ án duyệt |
| Rate limit, khóa API, chi phí | Không còn; thay bằng thời gian chạy CPU (§2.3) |

---

## 2. Quyết định kỹ thuật

### 2.1 Stack

| Hạng mục | Quyết định |
|---|---|
| Backend | Python 3.11, FastAPI, uvicorn, `sse-starlette`, pydantic v2, SQLite (WAL) |
| Frontend | React 18, Vite, TypeScript, Zustand, `react-markdown` + `remark-gfm`, `lucide-react`, `@fontsource-variable/dm-sans`, `@fontsource-variable/montserrat`, CSS thuần (không Tailwind), Vitest |
| Retrieval | `bm25s`, `faiss-cpu` (IndexFlatIP), `sentence-transformers`, tách từ `pyvi` |
| LLM | `llama-server` (llama.cpp) trong Docker, API tương thích OpenAI, một model tại một thời điểm |
| Docker | Compose; dịch vụ `web`, `api`, `tools`, `llm-cpu`; profile `cpu` (mặc định) và `external` |
| Cache | `diskcache` (SQLite) cho lệnh gọi LLM, embedding và điểm rerank |

### 2.2 Model

| Vai trò | Model | Ghi chú |
|---|---|---|
| Embedding | `intfloat/multilingual-e5-small` | Tiền tố `query: ` và `passage: `; vector chuẩn hóa |
| Reranker | `BAAI/bge-reranker-v2-m3` | Chỉ rerank top-10; `max_length` 384; cache điểm |
| LLM | Qwen2.5-1.5B-Instruct và 3B-Instruct, GGUF Q4_K_M | Tên repo và file là **CẦN XÁC MINH**. Dùng 1.5B khi phát triển; 3B cho demo và đánh giá chính |
| Tách từ | `pyvi` | Hàm tách từ cho truy vấn và văn bản phải giống hệt nhau |

### 2.2.1 Vị trí lưu model: tải về máy chủ, không phụ thuộc cache trong container

**Mọi model nằm trong `models/` của repo trên máy chủ** (thư mục này bị `.gitignore`), và container chỉ đọc chúng qua bind mount. Không dùng volume `hf_cache` (ghi đè `plan.md` §4.2) và không để model nằm trong cache của Hugging Face bên trong container.

```
models/
├── llm/    qwen2.5-3b-instruct-q4_k_m.gguf   qwen2.5-1.5b-instruct-q4_k_m.gguf   (tên file thật ghi ở docs/decisions.md)
├── embed/  multilingual-e5-small/            (thư mục đủ file để SentenceTransformer nạp được)
└── rerank/ bge-reranker-v2-m3/               (thư mục đủ file để CrossEncoder nạp được)
```

- Compose: `llm-cpu` mount `./models/llm:/models:ro`; `api` và `tools` mount `./models:/app/models` (`tools` ghi được để `download-models` lưu file; `api` chỉ đọc).
- Cấu hình dùng **đường dẫn cục bộ**, không dùng tên repo: `embedding.model_path: /app/models/embed/multilingual-e5-small`, `reranker.model_path: /app/models/rerank/bge-reranker-v2-m3`, `LLM_GGUF` trỏ tới file trong `models/llm`.
- `api` và `tools` (trừ lệnh `download-models`) chạy với `HF_HUB_OFFLINE=1` và `TRANSFORMERS_OFFLINE=1`, để chứng minh hệ thống chạy offline và báo lỗi ngay nếu thiếu file.
- Dữ liệu cũng lưu trên máy chủ: `data/raw` (tải bằng `local_dir`, không dùng cache).
- Có thể tải model **bằng Python trên máy chủ** (ví dụ Anaconda) hoặc bằng `tools download-models`; hai cách cho cùng cấu trúc thư mục. `download-models` phải **bỏ qua file đã có** (so kích thước) để không tải lại.

### 2.3 Hồ sơ CPU và ngân sách thời gian (ước lượng, phải đo ở T02)

- Cấu hình server: `-c 3072 -t <số nhân vật lý> -np 1`, model Q4_K_M.
- Ước lượng độ trễ một lượt với 3B: khoảng 40 đến 90 giây (rerank 5 đến 15 giây, analyzer 5 đến 15 giây, sinh 30 đến 60 giây); với 1.5B khoảng một nửa. **Chốt lại bằng `benchmark_speed.py`.**
- Quy tắc tiết kiệm: rerank top-10; ngữ cảnh 3 điều luật, mỗi điều cắt 1500 ký tự; bỏ analyzer ở lượt đầu; luôn bật cache; chạy các tác vụ dài (index, đánh giá sinh) vào ban đêm với `--resume`.
- Khi cần đổi model (M3 với 1.5B rồi M4 với 3B) thì đổi `LLM_GGUF` rồi khởi động lại dịch vụ `llm`; không chạy hai model cùng lúc.

### 2.4 Kiến trúc và luồng một lượt

```
Trình duyệt ─▶ web (nginx) ─▶ api (FastAPI) ─▶ SQLite (var/app.db)
                                  │ └─▶ index/ + data/  (BM25, FAISS, embedding, reranker trong tiến trình)
                                  ▼
                            llm (llama-server :8080)

POST /api/chat → Session từ DB → Pipeline.respond() phát sự kiện:
  [lượt 2+] status(analyze) → route
  status(retrieve) → status(rerank) → sources → (điểm top-1 < τ ? từ chối : status(generate) → token*) → final
```

`Pipeline` không biết gì về HTTP; API, CLI và code đánh giá dùng chung nó.

### 2.5 Môi trường Windows gốc (không WSL)

Chủ đồ án chạy **Windows** với **Docker Desktop** (chế độ Linux containers) và **Anaconda**, không dùng distro WSL (Docker Desktop vẫn dùng WSL2 nội bộ, điều này không ảnh hưởng). Các giả định bash hoặc Linux ở cả `plan.md` lẫn file này được ghi đè như sau; mọi chỗ ghi `make X` đọc là `python tasks.py X`.

| Giả định cũ | Thay bằng |
|---|---|
| `Makefile` và `make <mục tiêu>` | `tasks.py` ở thư mục gốc, chỉ dùng thư viện chuẩn của Python, chạy bằng `python tasks.py <mục tiêu>`. Mục tiêu: `build up down logs models data split chunk index calibrate eval-ret eval-gen eval-conv report test lint clean`; mỗi mục tiêu chỉ gọi `docker compose ...` |
| Script `.sh` (`smoke.sh`, `serve_llm.sh`) | Script Python (`scripts/smoke.py`). Chỉ những file chạy **bên trong container** mới được là shell script |
| Công cụ duyệt đọc phím đơn | `input()` có Enter (gõ `a`, `e`, `d`, `s`, `q` rồi Enter); không dùng `termios`, `tty`, `msvcrt`. Công cụ duyệt chạy **trên máy chủ** bằng Python của Anaconda, chỉ dùng thư viện chuẩn |
| Lệnh shell trong tài liệu (heredoc, `export`, `$(...)`, `\` xuống dòng) | Lệnh một dòng, hoặc Python. PowerShell 5.1 không có `&&`; dùng Python để nối nhiều bước |
| Xuống dòng kiểu Unix | `.gitattributes` với `* text=auto eol=lf` (bắt buộc; script chạy trong container cần LF); `git config core.autocrlf input`; chạy `git add --renormalize .` sau khi thêm file |
| SQLite (`var/app.db`, `.cache/`) trên bind mount | **Named volume** `app_var` và `app_cache`. SQLite ở chế độ WAL trên bind mount từ ổ Windows có rủi ro lỗi khóa file; T10 phải có test ghi và đọc đồng thời để kiểm tra |
| Các thư mục còn lại | Giữ bind mount: `./models`, `./data`, `./index`, `./results`, `./configs`, `./prompts` (để xem và sao lưu được) |
| Đường dẫn | Repo ở đường dẫn **không có dấu cách và ký tự có dấu**, ví dụ `C:\dev\legal-rag-chat`; trong compose chỉ dùng đường dẫn tương đối `./...` |
| Hot reload khi phát triển | Không bắt buộc. Nếu dùng thì bật polling (`usePolling: true` trong Vite) vì sự kiện file không truyền qua bind mount trên Windows |
| Hiệu năng bind mount | Chậm hơn ổ trong máy ảo Docker. Đo thời gian dựng index ở T06 và ghi vào `hardware_report.md`; nếu chậm bất thường, chuyển `index/` sang named volume |

Agent chạy lệnh qua PowerShell hoặc cmd của Windows trong thư mục repo. Khi cần xử lý tệp hoặc nối nhiều bước, viết bằng Python thay vì cố gắng viết shell.

---

## 3. Dữ liệu

### 3.1 Nguồn và cấu trúc (đã xác nhận ngày 07/12/2026)

Dataset `GreenNode/zalo-ai-legal-text-retrieval-vn` (MTEB/BEIR; thẻ ghi MIT; dữ liệu gốc thuộc Zalo AI Challenge 2021, ghi **cả hai nguồn** và kiểm tra điều khoản học thuật trong `data_card.md`). Dùng `corpus.jsonl`, `queries.jsonl`, `qrels/train.jsonl`, `qrels/test.jsonl`. Dự phòng: `nntoan209/ZaloLegal`.

- `corpus.jsonl`: `{_id, title, text}`, `_id = "<law_id>+<article_id>"` (ví dụ `01/2009/tt-bnn+1`), 61.425 dòng, mọi id đúng dạng, không trùng id.
- `queries.jsonl`: `{_id, text}`, 3.298 dòng **có lặp** (loại trùng theo `_id`).
- `qrels/*.jsonl`: `{query-id, corpus-id, score=1}`; train 2.505 dòng (2.432 câu), test 793 dòng (788 câu).
- **Phát hiện bắt buộc xử lý:** (a) corpus có cả `155/2020/nđ-cp` và `155/2020/nd-cp` (cùng nội dung) trong khi nhãn luôn dùng `nđ`, nên phải chuẩn hóa `law_key` và gộp bản trùng; (b) 24 câu xuất hiện ở cả train và test với nhãn khác nhau, nên phải hợp nhất nhãn theo `query-id`, kết quả 3.196 câu duy nhất; (c) 1.272 bản dư nội dung trước khi gộp; (d) văn bản chỉ đến năm 2021, nhiều nhãn trỏ tới văn bản đã hết hiệu lực (ví dụ Nghị định 100/2019); (e) 669 trong 3.298 dòng câu hỏi chứa "phạt".
- **Quyết định đã chốt:** chấp nhận dữ liệu cũ. Kết quả truy hồi chỉ có nghĩa là "đúng với nhãn của bộ dữ liệu". Giao diện, README và báo cáo ghi rõ "dữ liệu đến hết năm 2021, không phải tư vấn pháp lý". Không có chức năng nào khẳng định văn bản còn hiệu lực. Không đưa câu hỏi về mức phạt vào gợi ý ở màn hình chào. Gắn cờ `has_penalty_word` để báo cáo riêng.

### 3.2 Chia tập (ghi đè `plan.md` T04)

| Tập | Quy tắc |
|---|---|
| **Held-out laws** | 10 luật (theo `law_key`) **không có câu hỏi nào ở test chính thức**, có từ 3 câu hỏi (ở train) và không quá 150 điều. Loại khỏi mọi index, kể cả `alias_ids`. Câu hỏi của chúng vào `oos_questions.jsonl` (`held_out_law`) |
| **Test** (`test300`) | Mẫu ngẫu nhiên 300 câu (seed 42) từ test chính thức, nhãn đã hợp nhất. Mọi báo cáo chính dùng tập này |
| **Dev** | Mẫu ngẫu nhiên 200 câu từ train chính thức còn lại (đã loại held-out và 24 câu trùng với test). Dùng để chỉnh tham số và hiệu chuẩn ngưỡng |
| **Pool** | Phần train còn lại: lấy ví dụ few-shot, ghép hội thoại, phân tích; không dùng chỉnh tham số |
| **OOS** | Câu hỏi held-out (khoảng 30 đến 50) cộng 30 câu `off_topic` do chủ đồ án duyệt |
| **Corpus `tiny`** | 500 điều, chỉ cho test đơn vị |
| **Corpus `small`** | Toàn bộ điều của các luật có trong dev và test300, cộng khoảng 20 đến 30% luật nhiễu; không chứa held-out. **Đo kích thước thật** và ghi vào `splits.json` và `docs/decisions.md` |

### 3.3 Schema (JSONL)

```
articles.jsonl      {law_id, law_key, article_id, title, text, law_type, law_year, alias_ids}
chunks_<strategy>.jsonl  {chunk_id, law_id, law_key, article_id, clause, text, parent_id, n_tokens}
questions_<split>.jsonl  {qid, text, gold:[{law_key, article_id}], split, official_split, has_penalty_word}
oos_questions.jsonl      {qid, text, kind: held_out_law | off_topic}
conversations.jsonl      {conv_id, split, turns:[{user, turn_type, gold_standalone, gold_articles}]}
   turn_type ∈ standalone | follow_up | topic_switch | out_of_scope
```

`law_key` = `law_id` chữ thường, `đ` thành `d`, bỏ dấu; `law_id` giữ dạng hiển thị. Mọi chỉ số truy hồi tính trên khóa `(law_key, article_id)`; điều trong nhóm trùng nội dung với nhãn (`equivalent_keys`) cũng được tính đúng. Chi tiết: `plan.md` §6.1 và T03.

### 3.4 Dataset hội thoại T14 và ngoại lệ ChatGPT

- Mục tiêu: **20 hội thoại đã được chủ đồ án duyệt** (6 dev, 14 test), mỗi hội thoại đúng bốn lượt: `standalone`, `follow_up`, `topic_switch`, `out_of_scope`. Duyệt tay chưa được xem là hoàn tất cho tới khi người duyệt bấm `a`.
- Trạng thái hiện tại: bộ final đã được duyệt và đóng băng; số lượng, split, dấu vết review và SHA-256 được sinh trong `results/t14_final_dataset_freeze.json`. Không tự sửa hay tạo lại bộ final nếu chưa được chủ đồ án cho phép.
- Test dùng câu hỏi nguồn và topic switch chỉ từ `test300`; dev chỉ từ `questions_pool_in_small.jsonl`. Không trộn qid giữa split. OOS dev phải thuộc `oos_cal`; OOS test phải thuộc `oos_eval`. Gold của mỗi lượt pháp luật phải khớp câu nguồn và tồn tại trong corpus `small`.
- Ngoại lệ chuẩn bị dataset đã được chủ đồ án phê duyệt: 60 ứng viên được cung cấp với provenance khai báo ChatGPT GPT-6.2. Giữ nguyên file gốc ở repo root; đặt bản sao byte-identical tại `data/processed/conversations_raw.jsonl`. Không gọi ChatGPT hoặc LLM local khi tích hợp/duyệt dataset trong lượt hiện tại. Generator `chat-data` dùng local vẫn được giữ cho tái sử dụng sau khi có phê duyệt.
- **Bộ lọc tự động hiện có:** follow-up dài 4 đến 25 từ, khác hai câu gốc, không chứa tên/loại văn bản pháp luật hoặc số hiệu dạng năm, và không trùng follow-up khác.
- Chạy `scripts/validate_conversations.py` để xác minh schema, source qids, split isolation, gold, OOS split, filter và provenance trước duyệt. Duyệt bằng `scripts/review_conversations.py`: `a` chấp nhận, `e` sửa riêng follow-up và bắt buộc ghi lý do, `d` loại và bắt buộc ghi lý do, `s` bỏ qua, `q` lưu/thoát. Progress có hash dataset để resume an toàn; candidate gốc không bị sửa. Chỉ xuất final khi đủ đúng 6 dev và 14 test được con người chấp nhận.
- Ghi rõ trong báo cáo rằng bộ này nhỏ, bán tự động, có nguồn LLM ngoài ở bước chuẩn bị, chỉ dùng so sánh cấu hình; runtime và thực nghiệm chatbot vẫn offline.

---

## 4. Đặc tả tối thiểu của ứng dụng

Chi tiết đầy đủ: `plan.md` §7 (API), §8 (tính năng), §9 (giao diện). Dưới đây là phần bắt buộc cho phiên bản 1 tuần.

### 4.1 API (tiền tố `/api`, không xác thực, CORS chỉ cho origin của `web`)

| Method | Đường dẫn | Mô tả |
|---|---|---|
| GET | `/health` | `{status: ok\|degraded\|down, llm, index, embed, rerank}`; luôn HTTP 200 |
| GET | `/config` | profile, tên model, `corpus_label`, `snapshot_year` (= 2021), `suggestions` |
| GET | `/conversations` | Danh sách, mới nhất trước |
| POST | `/conversations` | Tạo hội thoại rỗng |
| GET | `/conversations/{id}` | Hội thoại kèm tin nhắn |
| PATCH | `/conversations/{id}` | Đổi tên `{title}` (1 đến 80 ký tự) |
| DELETE | `/conversations/{id}` | Xóa (cascade) |
| POST | `/chat` | Gửi tin nhắn, trả `text/event-stream` |
| POST | `/search` | Chỉ truy hồi, không LLM: `{query, k?}` → `{hits, timings}` |

`POST /chat` nhận `{conversation_id | null, message (1 đến 2000 ký tự), mode: "qa" | "search"}`. Hủy bằng `AbortController`; server phát hiện ngắt kết nối và lưu phần đã có với `truncated=1`. Tối đa một lượt sinh tại một thời điểm (semaphore); lượt chờ nhận `status(queued)`. Lược đồ SQLite: `plan.md` §6.2 (bỏ cột `feedback`).

### 4.2 Sự kiện SSE

| `event` | `data` |
|---|---|
| `meta` | `{conversation_id, user_message_id, assistant_message_id}` |
| `status` | `{step: queued\|analyze\|retrieve\|rerank\|generate, state: start\|done, ms?}` |
| `route` | `{type: phap_ly\|chao_hoi\|ngoai_pham_vi, standalone_q}` |
| `sources` | `{items: [{n, law_id, article_id, title, text, score, rank, law_year}]}` |
| `token` | `{text}` |
| `notice` | `{code, message}` (ví dụ `llm_unavailable`) |
| `final` | `{answer, citations: [n...], rejected, truncated, timings}` |
| `error` | `{code, message}` |

Thứ tự bình thường: `meta → [status(analyze) → route] → status(retrieve) → status(rerank) → sources → status(generate) → token* → final`. Nhịp tim `: ping` mỗi 15 giây. nginx tắt buffer (`proxy_buffering off`). Trích dẫn trong câu trả lời có dạng `[n]` (n là số nguồn).

### 4.3 Tính năng và Acceptance

| ID | Tính năng | Ưu tiên | Acceptance |
|---|---|---|---|
| F01 | Chat có streaming; Enter gửi, Shift+Enter xuống dòng; lưu và khôi phục hội thoại; nút Dừng khi đang sinh | P0 | Hỏi 3 câu liên tiếp, tải lại trang, lịch sử còn nguyên; dừng giữa chừng lưu `truncated` |
| F02 | Khối "Quá trình xử lý" thu gọn được: các bước, thời gian từng bước; mở khi đang chạy, thu gọn khi xong | P0 | Thấy từng bước chuyển trạng thái |
| F03 | Dòng "Câu hỏi được hiểu là: …" khi câu viết lại khác câu gốc (từ lượt 2) | P0 | Câu nối tiếp hiển thị câu độc lập |
| F04 | Trích dẫn: chip "Điều n" trong câu trả lời bấm mở bảng nguồn; thẻ nguồn gồm "Điều {article_id} · {law_id viết hoa} · {law_year}", đoạn văn (rút gọn 6 dòng), điểm, nhãn "Đã trích dẫn"; `[n]` ngoài biên bị loại | P0 | Bấm chip mở đúng nguồn |
| F05 | Chuyển chế độ "Hỏi đáp" / "Chỉ tìm điều luật" (gọi `/search`, không LLM) | P1 | Cùng câu hỏi cho kết quả đúng kiểu |
| F06 | Từ chối khi điểm top-1 dưới τ hoặc model trả `KHONG_DU_CAN_CU`; tin nhắn kiểu riêng (viền trái 4px secondary), vẫn hiện 3 nguồn gần nhất nhưng không trích dẫn | P0 | Câu off-topic và held-out bị từ chối |
| F09 | Thanh bên: danh sách hội thoại nhóm theo ngày, tạo mới, xóa có xác nhận, đổi tên tại chỗ (P1) | P0 | Tạo, xóa bền qua tải lại |
| F10 | Màn hình chào: h1 50px, mô tả, 4 thẻ gợi ý (lấy từ `/config`, đã kiểm chứng trả lời đúng, không chứa mức phạt) | P0 | Bấm gợi ý thì hội thoại bắt đầu |
| F13 | Suy giảm: LLM down thì banner và tự chuyển `search`; thiếu index thì banner lỗi nêu lệnh khắc phục | P1 | Tắt `llm`, banner xuất hiện, tìm kiếm vẫn chạy |
| F14 | Dòng cố định dưới ô nhập: "Chỉ để tham khảo, không phải tư vấn pháp lý. Dữ liệu đến hết năm 2021 và có thể đã thay đổi." | P0 | Luôn hiển thị, không bị che |
| F16 | Responsive 360, 768, 1280px; vòng focus nhìn thấy; `aria-label` cho nút biểu tượng | P1 | Không cuộn ngang ở 360px |

### 4.4 Giao diện: token bắt buộc

Bố cục chat gọn, lấy cảm hứng từ ChatGPT nhưng có nhận diện riêng cho trợ lý pháp luật Việt Nam (thanh bên 260px, cột chat giữa rộng tối đa 768px, ô nhập ở đáy, khối quá trình thu gọn); **không sao chép logo hay hình ảnh của sản phẩm khác**. Biểu trưng là ô vuông màu primary chứa biểu tượng `Scale` (lucide). Token trong `web/src/styles/tokens.css`:

```css
:root {
  --color-primary:#4176E6; --color-secondary:#152443; --color-accent:#4176E6;
  --color-bg:#F9F8F8;      --color-text:#575757;      --color-link:#4176E6;
  /* màu suy ra, không thêm màu ngoài danh sách này */
  --color-surface:#FFFFFF; --color-border:#E4E2E2; --color-primary-hover:#3562C4;
  --color-primary-tint:#EAEEF7; --color-muted:#6B6B6B; --color-danger:#B42318; --color-danger-tint:#FBEAE8;
  --font-body:"DM Sans Variable","DM Sans",system-ui,sans-serif;
  --font-heading:"Montserrat Variable","Montserrat",system-ui,sans-serif;
  --fs-body:14px; --lh-body:20px; --fs-caption:12px; --lh-caption:16px;
  --fs-h1:50px; --lh-h1:56px; --fs-h2:50px; --lh-h2:56px;
  --space-1:4px; --space-2:8px; --space-3:12px; --space-4:16px; --space-6:24px; --space-8:32px;
  --radius-sm:6px; --radius-md:8px; --radius-lg:12px;
  --radius-xl:16px; --radius-2xl:24px; --radius-full:9999px;
  --radius:var(--radius-md);
}
*,*::before,*::after { border-radius:var(--radius); box-sizing:border-box; }
```

Quy tắc: mọi khoảng cách là bội của 4px; dùng thang bo góc trong token, mặc định 8px; thân bài DM Sans 14px; tiêu đề Montserrat; **h1 và h2 50px chỉ dùng ở màn hình chào** (dưới 768px dùng `clamp(28px, 8vw, 50px)`), tiêu đề trong markdown của câu trả lời 16px; liên kết luôn gạch chân (`#4176E6` trên nền sáng chỉ đạt khoảng 4:1, dưới mức AA); chữ nhỏ dùng `--color-secondary` hoặc `--color-muted`; phông cài bằng `@fontsource` (không tải từ CDN); chuyển động chỉ đáp ứng thao tác (drawer 160ms), tôn trọng `prefers-reduced-motion`. Văn bản giao diện: chữ thường đầu câu, không in hoa toàn bộ, không thêm mũi tên trang trí sau chữ trên nút; lỗi phải nêu cách khắc phục. Bảng thành phần và chuỗi giao diện: `plan.md` §9.5 và §9.7.

---

## 5. Lịch 7 ngày và danh sách task

Cột "Chi tiết" chỉ mục của `plan.md` chứa thuật toán và hợp đồng. Phần "Ghi đè" là những chỗ file này khác `plan.md`. **DỪNG** nghĩa là agent báo cáo kết quả và chờ chủ đồ án xác nhận trước khi đi tiếp.

| Ngày | Task | Mốc cuối ngày |
|---|---|---|
| 0 | Chủ đồ án chuẩn bị môi trường (§11) | Docker chạy, repo có `plan.md`, `plan_1week.md`, `AGENTS.md` |
| 1 | T00 T01 T02 T03 | Container chạy; `articles.jsonl` hợp lệ **(DỪNG)** |
| 2 | T04 T05 T06 | Index dùng được; bảng E1 trên dev **(DỪNG)** |
| 3 | T07 T08 T09 | Một câu hỏi đi trọn vòng truy hồi, sinh, trích dẫn qua CLI **(DỪNG)** |
| 4 | T10 T11 T12 T13, T14 chạy nền buổi tối | `docker compose up` ra demo một lượt **(DỪNG)** |
| 5 | T15 T16 T17 T18 | 20 hội thoại đã duyệt; demo nhiều lượt **(DỪNG sau T14 để duyệt)** |
| 6 | T19 T22 T24 | Bảng E, M, G; chủ đồ án duyệt 30 mẫu trả lời **(DỪNG)** |
| 7 | T25 T26 | Bản phát hành từ repo sạch **(DỪNG)** |

### Ngày 1

**T00. Khởi tạo repo và nền Docker (P0).** Chi tiết: `plan.md` §3, §4, T00.
- Ghi đè: compose chỉ có `web`, `api`, `tools`, `llm-cpu` (cộng profile `external` không có dịch vụ LLM, `api` gọi `LLM_BASE_URL` trên máy chủ); bỏ mọi dịch vụ GPU; **bỏ volume `hf_cache`, dùng bind mount `./models` theo §2.2.1**; không có `requirements/gpu.txt`, không có `google-genai`, không có `GEMINI_API_KEY`. `requirements/eval.txt` chỉ cần `pandas`, `matplotlib`. **thay `Makefile` bằng `tasks.py`** (§2.5) với các mục tiêu `build up down logs models data index calibrate eval-ret eval-gen eval-conv report test lint clean`; thêm `.gitattributes` (`* text=auto eol=lf`); named volume `app_var` và `app_cache` cho SQLite.
- Acceptance:
  - [ ] `docker compose build` thành công; `docker compose run --rm tools --help` liệt kê các lệnh CLI.
  - [ ] `python tasks.py lint` và `python tasks.py test` chạy được.
  - [ ] Không có bí mật hay khóa API nào trong repo; `.env.example` không có Gemini.

**T01. Cấu hình, tiện ích, cache (P0).** Chi tiết: `plan.md` T01.
- Ghi đè: bỏ `utils/device.py` (CPU cố định, khóa `device` chỉ nhận `cpu`). Giữ `config.py`, `utils/{io,text,seed,timing}.py`, `generation/cache.py`.
- Acceptance:
  - [ ] Test gộp cấu hình (profile ghi đè mặc định, env ghi đè profile, thiếu khóa thì báo lỗi rõ); test cache (lần hai trúng, đổi tham số thì không trúng).

**T02. Tải model và đo tốc độ (P0).** Chi tiết: `plan.md` T02.
- Ghi đè: chỉ tải Qwen2.5-1.5B và 3B (GGUF Q4_K_M), e5-small, reranker, **vào `models/` theo bố cục ở §2.2.1** (dùng `local_dir`, bỏ qua file đã có, kiểm tra đủ file bằng cách nạp thử embedding và reranker từ đường dẫn cục bộ). Ghi `docs/hardware_report.md` và **chốt**: model dùng khi phát triển, model cho demo, `rerank_top_n`, `chars_per_token`.
- Acceptance:
  - [ ] `python tasks.py models` tải đủ vào `models/`; nạp được embedding và reranker từ đường dẫn cục bộ khi `HF_HUB_OFFLINE=1`; báo cáo tốc độ có số thật (embed chunk/giây, độ trễ rerank, token/giây prefill và sinh).

**T03. Tải và chuẩn hóa dữ liệu (P0).** Chi tiết: `plan.md` T03 (dùng nguyên văn; đã cập nhật theo dữ liệu thật).
- Acceptance:
  - [ ] Đúng 3.196 câu duy nhất, mọi câu có nhãn, mọi nhãn tồn tại trong corpus sau khi gộp; khóa `(law_key, article_id)` duy nhất.
  - [ ] `data_card.md` ghi nguồn, giấy phép, số điều trước và sau khi gộp, số nhóm trùng nội dung còn lại, cảnh báo hiệu lực.

### Ngày 2

**T04. Chia tập, held-out, corpus con (P0).** Chi tiết: `plan.md` T04. Ghi đè: §3.2 của file này (`test300`, dev 200, chỉ `tiny` và `small`).
- Ngoài ra: tạo 30 câu `off_topic` (câu rõ ràng không liên quan pháp luật, đa dạng chủ đề); chủ đồ án sẽ liếc qua.
- Acceptance:
  - [ ] Test: không câu hỏi nào ở hai tập; held-out (kể cả alias) không có trong corpus nào; chạy hai lần cho kết quả giống hệt; mọi nhãn dev/test có trong `small`.
  - [ ] `splits.json` ghi kích thước thật của `small`.

**T05. Chunking (P0).** Chi tiết: `plan.md` T05. Ghi đè: chỉ hai chiến lược `fixed` và `structure`.
- Acceptance:
  - [ ] Test: Điều ngắn giữ nguyên; Điều dài tách đúng khoản và mỗi chunk có tiêu đề; nối lại phủ toàn văn; `chunk_id` duy nhất; kết quả xác định.

**T06. Index, chỉ số, `run_experiment`, E1 (P0).** Chi tiết: `plan.md` T06.
- Ghi đè: chỉ dựng index cho corpus `small` (và `tiny` cho test). **Chạy dựng index vào buổi tối.** Đặt `--final` làm guard cho tập test. E1 chạy trên **dev**.
- Acceptance:
  - [ ] Test metrics với ví dụ tay; chạy hai lần cho metrics giống hệt; `index` rồi `eval-ret` chạy hết trên `tiny` dưới 2 phút.
  - [ ] Bảng E1 (BM25 vs dense) trên dev trong `experiment_log.md`.

### Ngày 3

**T07. Hybrid, reranker, E2, E3 (P0).** Chi tiết: `plan.md` T07.
- Ghi đè: rerank top-10, cache điểm; E2 chỉ so `fixed` với `structure`; **không** có chế độ tắt rerank trong ứng dụng (ngưỡng từ chối dựa trên điểm rerank); E3 là thí nghiệm ngoại tuyến bật/tắt rerank.
- Acceptance:
  - [ ] Test RRF bằng ví dụ tay; test reranker bằng model giả; bảng E1 đến E3 trên dev (nếu hybrid không hơn nhánh tốt nhất thì ghi giải thích, không giấu).

**T08. LLM client và dịch vụ LLM (P0).** Chi tiết: `plan.md` T08.
- Ghi đè: **chỉ một client kiểu OpenAI-compatible**; không có `GeminiClient`. Cần `fake_llm.py` (stream, JSON mode, `/health`) cho test API.
- Acceptance:
  - [ ] Test với fake server (stream, JSON mode, timeout, retry, cache); `curl` đến `llm-cpu` trả lời thật; `tools benchmark` ghi số liệu.

**T09. Prompt, sinh câu trả lời, trích dẫn, ngưỡng từ chối (P0).** Chi tiết: `plan.md` T09.
- Ghi đè: hiệu chuẩn một ngưỡng `τ` trên điểm rerank (dev 200 câu và OOS); bỏ `tau_no_rerank`. Mã đánh dấu `KHONG_DU_CAN_CU`.
- Acceptance:
  - [x] Test trích dẫn (`[0]`, `[9]`, lặp), ngân sách token, từ chối với LLM giả; `index/calibration.json` có `τ` và chỉ số.
  - [x] Chạy thử qua CLI 10 câu: trích dẫn đúng điều và từ chối đúng câu off-topic.

### Ngày 4

**T10. API v1 (P0).** Chi tiết: `plan.md` T10 và §7. Ghi đè: §4.1, §4.2 của file này (bỏ `feedback`, `export`, `regenerate`).
- Acceptance:
  - [ ] Test API (`httpx.AsyncClient`, LLM giả, index nhỏ): health, CRUD hội thoại, thứ tự sự kiện `chat`, ngắt kết nối lưu `truncated`, LLM down thì `notice` và chuyển `search`, kiểm tra đầu vào.
  - [ ] Test ghi và đọc đồng thời SQLite (WAL) trên named volume qua `app_var`.
  - [ ] Luồng sự kiện đúng thứ tự (kiểm tra bằng script Python đọc SSE, không dùng `curl -N` trong cmd).

**T11. Web: khung dự án và hệ thiết kế (P0).** Chi tiết: `plan.md` T11, §9. Token: §4.4 của file này.
- Acceptance:
  - [ ] Test Vitest cho parser SSE (mảnh bị cắt giữa chừng, nhiều sự kiện một mảnh, UTF-8 bị cắt); phông tải được khi chặn mạng; thành phần dùng thang bo góc token đã duyệt.

**T12. UI chat v1 (P0).** Chi tiết: `plan.md` T12. Làm F01, F02 (phiên bản đơn giản), F04, F06 (hiển thị), F10, F14.
- Acceptance:
  - [ ] Test `citations.ts`, `Composer`, Markdown không chạy `<script>`.
  - [ ] **Demo một lượt hoàn chỉnh bằng Docker.**

**T13. Thanh bên lịch sử (P0).** Chi tiết: `plan.md` T13. Ghi đè: bỏ ô tìm kiếm; giữ danh sách nhóm theo ngày, tạo mới, xóa có xác nhận; đổi tên tại chỗ là P1.
- Acceptance:
  - [ ] F09 đạt; trạng thái từ `/api/health` (F13) hoạt động.

**T14. Chuẩn bị và duyệt hội thoại ứng viên (P0).** Chi tiết: §3.4 của file này; quy định này ghi đè phương pháp sinh local trong `plan.md` T14 cho dataset hiện tại.
- Xác minh 60 ứng viên GPT-6.2 đã được cung cấp, dùng bộ lọc tự động; không gọi LLM. Sửa generator local để chọn topic-switch cùng split.
- Acceptance:
  - [ ] `data/processed/conversations_raw.jsonl` có 60 ứng viên qua validation; file gốc ở repo root được giữ nguyên.
  - [ ] Công cụ review resume được, không tự đánh dấu đã duyệt, và chỉ xuất final sau khi người duyệt chấp nhận đủ 6 dev/14 test.
  - [x] Bộ final hiện tại đã được người duyệt chấp nhận và đóng băng; chi tiết lấy từ `results/t14_final_dataset_freeze.json`.

**DỪNG (cuối ngày 4):** chủ đồ án thử tay 20 câu trên giao diện và chụp 3 ảnh màn hình.

### Ngày 5

**T15. Session (P0).** Chi tiết: `plan.md` T15. Ghi đè: **không có tóm tắt cuốn chiếu** (`memory.py` bị bỏ); chỉ cửa sổ trượt 3 lượt và danh sách điều đã trích.
- Acceptance:
  - [ ] Test: cửa sổ giữ đúng 3 lượt; `from_db` và `to_state` khôi phục đúng.

**T16. Analyzer và pipeline đa lượt (P0).** Chi tiết: `plan.md` T16.
- Ghi đè: **ba loại lượt** `phap_ly`, `chao_hoi`, `ngoai_pham_vi`; bỏ `lam_ro` và `meta`. Bỏ analyzer ở lượt đầu; chào hỏi nhận bằng regex. JSON mode, thử lại 2 lần, fallback về câu gốc (ghi cờ `fallback`). Few-shot 4 đến 6 ví dụ tiếng Việt (nối tiếp, đổi chủ đề, ngoài phạm vi, chào hỏi).
- Acceptance:
  - [ ] Test với LLM giả: từng loại route; fallback khi JSON sai; đổi chủ đề không kéo ngữ cảnh cũ.
  - [ ] Chạy đúng trên 10 hội thoại mẫu từ `data/sample`.

**T17. Tích hợp đa lượt vào API và UI (P0).** Chi tiết: `plan.md` T17. Làm F02 đầy đủ, F03, F06.
- Acceptance:
  - [ ] F02, F03, F06 đạt trên Docker; **demo nhiều lượt**.

**T18. Công cụ duyệt (P0).** Chi tiết: `plan.md` T18. Viết `scripts/review_conversations.py` và `scripts/review_answers.py` (hiển thị câu hỏi, câu trả lời, nguồn; phím nhập nhãn `correct`, `faithful`, `citation_ok` mỗi cái 0 hoặc 1 kèm ghi chú; tự lưu tiến độ, mở lại thì tiếp tục; chạy trên máy chủ bằng Python của Anaconda, nhập bằng `input()` có Enter, theo §2.5).
- Acceptance:
  - [ ] Công cụ chạy trong container; tiến độ không mất khi thoát giữa chừng.

**DỪNG (ngày 5):** chủ đồ án duyệt 20 hội thoại (khoảng 2 đến 3 giờ). Sáng ngày 6 nếu chưa đủ 20 thì chốt 10 và ghi rõ cỡ mẫu nhỏ.

### Ngày 6

**T19. Chỉ số hội thoại, M1 đến M4 và oracle (P0).** Chi tiết: `plan.md` T19 (ghi đè theo §6).
- Acceptance:
  - [ ] Bảng M1 đến M4 và oracle, tách riêng lượt đầu, lượt nối tiếp và đổi chủ đề.

**T22. Đánh giá sinh (P0).** Chi tiết: `plan.md` T22. Ghi đè: không judge LLM; chỉ số tự động trên 50 câu test và OOS; **chủ đồ án duyệt 30 mẫu** bằng `review_answers.py`; chỉ G1 (prompt thường và prompt ràng buộc) và G2 (1.5B và 3B).
- Acceptance:
  - [ ] Bảng G1, G2; tệp nhãn duyệt tay lưu trong `results/`.
  - [ ] Chạy cuối cùng trên test300 bằng `--final` (E1 đến E3).

**T24. Phân tích lỗi và bảng (P0).** Chi tiết: `plan.md` T24. Ghi đè: không bootstrap CI (báo số mẫu và số đếm thô); phân loại lỗi trên ít nhất 20 mẫu vào các nhóm: không truy hồi được, truy hồi đúng nhưng sinh sai, trích dẫn sai, viết lại sai, từ chối sai; báo cáo riêng nhóm câu chứa "phạt".
- Acceptance:
  - [ ] Mọi bảng và hình trong báo cáo sinh bằng một lệnh (`python tasks.py report`).

**DỪNG (ngày 6):** chủ đồ án duyệt 30 mẫu trả lời và đọc phân tích lỗi.

### Ngày 7

**T25. Hoàn thiện (P0).** `scripts/smoke.py` (`docker compose up -d`, đợi healthy, gọi `/api/search` và `/api/chat`, kiểm tra có `final`); `docs/demo_script.md` (5 phút: tìm kiếm, hỏi đáp, câu nối tiếp, đổi chủ đề, từ chối); README đầy đủ (cài đặt, lệnh chạy, kết quả chính, cảnh báo dữ liệu 2021); 3 ảnh chụp màn hình trong `reports/`.

**T26. Kiểm tra bản phát hành (P0).** Clone mới, `copy .env.example .env`, chỉ làm theo README; ghi và sửa lỗi; gắn tag `v1.0`. Cung cấp cho báo cáo: bảng, hình, số liệu, bố cục chương.
- Acceptance (T25 và T26):
  - [ ] `docker compose up` từ repo sạch ra giao diện chạy được; smoke test qua.
  - [ ] Không có file nào của `data/`, `models/`, `.env` trong image (`docker history`, `.dockerignore`).

---

## 6. Đánh giá

### 6.1 Thí nghiệm

| ID | So sánh | RQ | Tập |
|---|---|---|---|
| E1 | BM25 / dense / hybrid | RQ1 | dev để chỉnh, test300 chạy cuối |
| E2 | Chunking `fixed` / `structure` (và parent-document) | RQ1 | như trên |
| E3 | Bật/tắt rerank (top-10) | RQ1 | như trên |
| G1 | Prompt thường / prompt ràng buộc và trích dẫn | RQ2 | 50 câu test + OOS |
| G2 | Qwen 1.5B / 3B | RQ2 | như trên |
| M1 | Câu gốc | RQ3 | hội thoại test |
| M2 | Nối toàn bộ câu hỏi người dùng trước với câu hiện tại | RQ3 | như trên |
| M3 | Viết lại bằng 1.5B | RQ3 | như trên |
| M4 | Viết lại bằng 3B | RQ3 | như trên |
| Oracle | Dùng `gold_standalone` làm truy vấn (cận trên) | RQ3 | như trên |

### 6.2 Chỉ số

- **Truy hồi:** Recall@1/5/10, MRR, nDCG@10 ở cấp Điều trên khóa `(law_key, article_id)` (điều trong nhóm `equivalent_keys` của nhãn cũng đúng).
- **Sinh (tự động):** citation validity (`n` thuộc nguồn); citation precision (điều trích thuộc nhãn đúng); precision và recall của từ chối trên tập OOS so với câu có thể trả lời.
- **Sinh (duyệt tay 30 mẫu):** `correct` (đúng ý chính so với điều luật nhãn), `faithful` (mọi ý có trong nguồn), `citation_ok`.
- **Hội thoại (chỉ truy hồi):** Recall@5 theo loại lượt; conversation success (mọi lượt đạt Recall@5); độ chính xác route (`ngoai_pham_vi` so với các loại khác); độ trễ analyzer.
- **Hiệu năng:** độ trễ p50 và p95 từng bước, ghi kèm profile và model.

### 6.3 Quy trình và cách đọc kết quả

- Chỉnh tham số trên dev; test300 chạy **một lần cuối** bằng `--final`; lưu `predictions.jsonl` để phân tích lỗi; ghi `config.yaml` của mỗi lần chạy.
- Báo cáo số mẫu và số đếm thô. Với 300 câu, chênh lệch dưới khoảng 5 điểm phần trăm coi là chưa kết luận được (đây là quy tắc ngón tay cái, không phải kiểm định).
- Hạn chế phải nêu: dữ liệu bản chụp năm 2021 và nhiều nhãn đã hết hiệu lực; nhãn truy hồi có thể chưa đầy đủ; bộ hội thoại bán tự động và nhỏ; corpus `small` dễ hơn corpus đầy đủ; duyệt tay chỉ một người; không có judge độc lập.

---

## 7. Cấu trúc repo (rút gọn)

```
legal-rag-chat/
├── plan.md  plan_1week.md  AGENTS.md  README.md
├── tasks.py  .gitattributes  docker-compose.yml  .env.example  .gitignore  .dockerignore  pyproject.toml
├── docker/            api.Dockerfile  web.Dockerfile  nginx.conf
├── requirements/      base.txt  api.txt  eval.txt  dev.txt
├── configs/           default.yaml  retrieval.yaml  generation.yaml  profiles/cpu.yaml  experiments/
├── prompts/           analyzer_vi.txt  answer_vi.txt  gen_followup_vi.txt
├── src/legalrag/
│   ├── cli.py  config.py
│   ├── utils/         io.py  text.py  seed.py  timing.py
│   ├── data/          download.py  parse_corpus.py  subset.py  split.py  chunking.py  make_conversations.py
│   ├── retrieval/     bm25.py  dense.py  index.py  hybrid.py  reranker.py  retriever.py
│   ├── generation/    llm_client.py  cache.py  prompts.py  answer.py  citation.py
│   ├── chat/          session.py  analyzer.py  pipeline.py  events.py
│   ├── api/           main.py  settings.py  deps.py  schemas.py  sse.py  db.py  repository.py
│   │   └── routes/    chat.py  conversations.py  search.py  system.py
│   └── evaluation/    retrieval_metrics.py  generation_metrics.py  conversation_metrics.py  run_experiment.py  report.py
├── web/src/           main.tsx  App.tsx  i18n/vi.ts  api/{client,sse,types}.ts  state/store.ts  hooks/useChatStream.ts
│                      components/{Sidebar,ChatView,MessageList,UserMessage,AssistantMessage,ProcessPanel,
│                                  CitationChip,SourcesDrawer,Composer,WelcomeScreen,DisclaimerBar,Markdown,StatusBanner}
│                      styles/{tokens,base,components}.css  utils/citations.ts
├── scripts/           download_models.py  benchmark_speed.py  review_conversations.py  review_answers.py  smoke.py
├── tests/backend/     fixtures/fake_llm.py  (chunking, metrics, rrf, citation, session, analyzer, api)
├── data/  models/  index/  var/  results/  reports/
└── docs/              data_card.md  decisions.md  experiment_log.md  hardware_report.md
                       annotation_guideline.md  demo_script.md  third_party.md
```

Vai trò từng file: xem `plan.md` §3 (cây thư mục có chú thích) và bảng file ở mục 8 của kế hoạch 4 tuần; các file không có trong cây trên (ví dụ `memory.py`, `judge.py`, `stats.py`, `device.py`, `SettingsDrawer`, `TraceDrawer`) **không được tạo**.

---

## 8. Lệnh chạy

```bat
copy .env.example .env                                   # COMPOSE_PROFILES=cpu; không có khóa API nào
docker compose build
docker compose run --rm tools download-models         # tải model đã được phê duyệt; bỏ qua file đã có
docker compose run --rm tools data                     # tải, chuẩn hóa, chia tập, chunk
docker compose run --rm tools index                    # BM25 + FAISS (chạy buổi tối)
docker compose run --rm tools calibrate                # hiệu chuẩn ngưỡng từ chối
docker compose up -d                                   # mở http://localhost:3000
docker compose run --rm tools eval-ret --config configs/experiments/e03_hybrid_rerank.yaml
docker compose run --rm tools chat-data                # tùy chọn: generator local, chỉ khi được duyệt
python scripts/validate_conversations.py                # validation; chạy từ repo root
python scripts/review_conversations.py                  # trong PowerShell đã kích hoạt vsc_py_env
docker compose run --rm tools eval-conv
docker compose run --rm tools eval-gen
python tasks.py report
```

Đổi model cho M3 và M4: đặt `LLM_GGUF` (ví dụ file 1.5B, rồi file 3B) trong `.env` và `docker compose up -d --force-recreate llm-cpu`. Nếu image `llama-server` lỗi hoặc không dùng được: chạy `llama-server` hoặc Ollama trên máy chủ, đặt `LLM_BASE_URL=http://host.docker.internal:8080/v1` và dùng profile `external`.

---

## 9. Rủi ro và quy tắc cắt giảm

| Rủi ro | Xử lý |
|---|---|
| Embed hoặc dựng index quá chậm | Thu nhỏ `small` (chỉ luật của dev/test300 cộng ít nhiễu), `max_seq_length` ngắn hơn; chạy ban đêm; cache |
| Rerank chậm | Top-10, mẫu nhỏ hơn cho đánh giá, cache điểm |
| Model local viết câu nối tiếp kém | Tăng số ứng viên, dùng 3B, chủ đồ án sửa tay bằng phím `e`; chấp nhận 10 hội thoại và ghi rõ |
| JSON của analyzer sai | Retry 2 lần rồi fallback về câu gốc; đo tỉ lệ `fallback` |
| Image `llama-server` lỗi | Profile `external` (chạy trên máy chủ) |
| Một luật hai cách viết hoặc 24 câu nhãn chia hai file | Đã xử lý ở T03 (`law_key`, hợp nhất nhãn) |
| Nhãn trỏ tới văn bản đã hết hiệu lực | Đã chấp nhận; cảnh báo ở giao diện; báo cáo riêng nhóm "phạt" |
| Trễ lịch | Áp dụng thứ tự cắt bên dưới |

**Thứ tự cắt khi trễ:** (1) G2 chỉ còn dùng 3B (bỏ so sánh 1.5B) → (2) M2 → (3) đổi tên hội thoại (P1) và F13 → (4) F05 (chế độ tìm kiếm) → (5) chỉ giữ 10 hội thoại.
**Điểm go/no-go:** cuối ngày 2 (index chưa xong thì thu nhỏ corpus); cuối ngày 4 (nếu giao diện v1 chưa chạy thì **bỏ giao diện đa lượt**, làm đa lượt như thí nghiệm dòng lệnh; demo vẫn là bản một lượt); sáng ngày 6 (chưa đủ 20 hội thoại thì chốt 10).
**Không cắt:** T00 đến T10, T12, T16, T17, T19, T22, T24, T26.

---

## 10. Định nghĩa hoàn thành

- [ ] `docker compose up` từ repo sạch ra giao diện chạy được theo README, chạy offline (không cần mạng sau `download-models`).
- [ ] Model nằm trong `models/` trên máy chủ; `api` chạy được khi `HF_HUB_OFFLINE=1`.
- [ ] Các tính năng P0 (F01, F02, F03, F04, F06, F09, F10, F14) đạt Acceptance.
- [ ] Bảng E1 đến E3, G1, G2, M1 đến M4 và oracle có số liệu thật kèm profile, model và cỡ mẫu.
- [ ] Bộ hội thoại đã duyệt (20 hoặc 10 nếu ghi rõ); 30 nhãn duyệt tay lưu trong `results/`.
- [ ] `python tasks.py lint` và `python tasks.py test` xanh; không có bí mật hay dữ liệu bản quyền trong repo; không có chuỗi `GEMINI` trong mã và cấu hình.
- [ ] `docs/decisions.md` ghi mọi điểm CẦN XÁC MINH đã kiểm tra; `docs/third_party.md` ghi mã mượn (nếu có).

---

## 11. Việc của chủ đồ án (agent không làm thay)

| Khi nào | Việc | Thời gian ước lượng |
|---|---|---|
| Ngày 0 | Kiểm tra Docker, ổ đĩa từ 20 GB, RAM, số nhân; tạo repo, đặt `plan.md`, `plan_1week.md`, `AGENTS.md`, `.gitignore`; cho agent chạy trên máy của bạn có quyền Docker; kiểm tra truy cập Hugging Face và **tải sẵn model vào `models/` của repo** (§2.2.1) | 2 đến 3 giờ |
| Ngày 1 | Đọc `hardware_report.md`, chốt model và kích thước mẫu; kiểm tra số liệu dữ liệu; đọc điều khoản dữ liệu Zalo | 3 đến 4 giờ |
| Ngày 2 | Liếc qua 30 câu `off_topic`; xem bảng E1; quyết định go/no-go về kích thước corpus | 2 giờ |
| Ngày 3 | Thử tay vài câu qua CLI; bắt đầu khung báo cáo (30 đến 60 phút mỗi ngày từ hôm nay) | 3 giờ |
| Ngày 4 | Thử tay 20 câu trên giao diện, ghi lỗi; chụp 3 ảnh màn hình; quyết định go/no-go về giao diện đa lượt | 3 giờ |
| Ngày 5 | Duyệt 20 hội thoại bằng công cụ (phím `e` sửa câu nối tiếp khi model local viết kém) | 4 đến 5 giờ |
| Ngày 6 | Duyệt tay 30 mẫu trả lời; đọc phân tích lỗi, chọn 5 đến 10 ví dụ cho báo cáo; gắn ghi chú riêng cho nhóm câu chứa "phạt" | 4 giờ |
| Ngày 7 | Viết nốt báo cáo, làm slide, tập thuyết trình, quay video dự phòng; kiểm tra repo sạch | 6 đến 8 giờ |

Giờ ở bảng là thời gian chủ động của bạn (ước lượng); chưa tính thời gian chờ agent chạy hoặc xử lý lỗi môi trường. Nên chừa 1 đến 2 giờ dự phòng ở ngày 7.