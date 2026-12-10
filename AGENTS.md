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
4. Không dùng dịch vụ ngoài lúc chạy (không Gemini, không OpenAI, không khóa API).
   Chỉ được truy cập Internet ở bước `download-models`. `api` chạy với `HF_HUB_OFFLINE=1`.
5. Không commit: `data/`, `models/`, `index/`, `.cache/`, `var/`, `.env`, kết quả chạy lớn, khóa hoặc token.
6. Mọi số liệu trong tài liệu và báo cáo phải sinh từ `results/`. Không tự điền hay làm tròn.
7. Mượn mã từ repo khác chỉ khi giấy phép cho phép; ghi vào `docs/third_party.md`.
8. Commit nhỏ, message dạng `T07: ...`; chạy `python tasks.py lint` và `python tasks.py test` trước mỗi commit.
9. Cuối mỗi ngày báo cáo: việc đã làm, Acceptance đạt hay chưa, vấn đề, câu hỏi cho chủ đồ án.
10. Không xóa hay ghi đè file ngoài thư mục repo; không chạy lệnh phá hủy
    (`rmdir /s`, `del /s`, `docker system prune`, `docker volume rm`) trừ khi được yêu cầu.
11. Model và dữ liệu đã tải sẵn trong `models/` và `data/`: kiểm tra trước, chỉ tải phần còn thiếu.