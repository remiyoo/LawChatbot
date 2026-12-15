# AGENTS.md

Đọc theo thứ tự: `plan_1week.md` (kế hoạch thực thi, ưu tiên cao nhất), rồi `plan.md`
(đặc tả chi tiết, chỉ tra cứu khi `plan_1week.md` chỉ tới). Khi hai file mâu thuẫn, `plan_1week.md` thắng.

## Môi trường (bắt buộc đọc)
- Máy chủ là **Windows** với Docker Desktop (Linux containers) và Anaconda. 
- Chạy lệnh qua PowerShell hoặc cmd, trong thư mục repo. Không dùng `make`, bash, heredoc,
  `export`, `$(...)`. Dùng `docker compose ...` hoặc `python tasks.py <mục tiêu>`.
- Cần xử lý tệp hoặc nối nhiều bước thì viết bằng Python (chỉ thư viện chuẩn nếu chạy trên máy chủ).
- Mọi mã ứng dụng chạy **trong container**. Máy chủ chỉ chạy `docker compose`, `tasks.py`
  và các script duyệt dữ liệu bằng Python của Anaconda.
- File shell chỉ được tồn tại nếu chạy bên trong container, và phải dùng xuống dòng LF.
- Đường dẫn trong compose dùng dạng tương đối `./...`. Model nằm trong `models/` trên máy chủ.
- Sử dụng môi trường python vsc_py_env

## Quy tắc bắt buộc
1. Làm đúng thứ tự task ở `plan_1week.md` §5; dừng ở mọi mốc "DỪNG" và báo cáo.
2. Không làm việc thuộc nhóm "Bỏ" (§1.2). Muốn thêm việc thì hỏi trước.
3. Không đoán các điểm "CẦN XÁC MINH": kiểm tra bằng lệnh hoặc tài liệu, ghi vào `docs/decisions.md`.
4. Cho phép truy cập Internet trong quá trình chuẩn bị môi trường, cài đặt dependencies,
tải Docker base images, build ứng dụng và tra cứu tài liệu kỹ thuật cần thiết.
Chỉ tải dependencies và images phục vụ kiến trúc đã được phê duyệt. Runtime của chatbot
và các thực nghiệm RAG phải hoạt động offline sau khi hoàn thành cài đặt/build.
Ngoại lệ có phạm vi hẹp đã được chủ đồ án phê duyệt: ChatGPT GPT-6.2 chỉ được dùng để
chuẩn bị dataset ứng viên T14; không dùng cho runtime hoặc thực nghiệm chatbot. Chỉ gửi
câu hỏi nguồn đã được duyệt cho mục đích đó; tuyệt đối không gửi lịch sử hội thoại thật
hay dữ liệu người dùng. Không gọi LLM local hoặc API LLM trong lượt triển khai hiện tại:
dataset GPT-6.2 đã được chủ đồ án cung cấp. Không tải thêm model hoặc dataset nếu chưa
được phê duyệt. Giữ `HF_HUB_OFFLINE=1` và `TRANSFORMERS_OFFLINE=1` tại runtime.
Dataset T14 hiện đã có bản cuối được duyệt và đóng băng tại
`data/processed/conversations.jsonl`; không tạo lại, sửa nội dung hoặc đổi gold labels
nếu chưa được chủ đồ án phê duyệt. Dùng `results/t14_final_dataset_freeze.json` làm
bằng chứng chính thức về counts, SHA-256 và trạng thái review.
5. Không commit: `data/`, `models/`, `index/`, `.cache/`, `var/`, `.env`, kết quả chạy lớn, khóa hoặc token.
6. Mọi số liệu trong tài liệu và báo cáo phải sinh từ `results/`. Không tự điền hay làm tròn.
7. Mượn mã từ repo khác chỉ khi giấy phép cho phép; ghi vào `docs/third_party.md`.
8. Commit nhỏ, message dạng `T07: ...`; chạy `python tasks.py lint` và `python tasks.py test` trước mỗi commit.
9. Cuối mỗi ngày báo cáo: việc đã làm, Acceptance đạt hay chưa, vấn đề, câu hỏi cho chủ đồ án.
10. Không xóa hay ghi đè file ngoài thư mục repo; không chạy lệnh phá hủy
    (`rmdir /s`, `del /s`, `docker system prune`, `docker volume rm`) trừ khi được yêu cầu.
11. Model và dữ liệu đã tải sẵn trong `models/` và `data/`: kiểm tra trước, chỉ tải phần còn thiếu.
12. Chỉ nói chuyện và suy luận bằng Tiếng Anh hoặc Tiếng Việt, tuyệt đối không sử dụng ngôn ngữ khác.