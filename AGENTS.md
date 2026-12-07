# AGENTS.md
Đọc theo thứ tự: `plan_1week.md` (kế hoạch thực thi, ưu tiên cao nhất), rồi `plan.md`
(đặc tả chi tiết, chỉ tra cứu khi plan_1week.md chỉ tới).

## Quy tắc bắt buộc
1. Làm đúng thứ tự task ở plan_1week.md §5; dừng ở mọi mốc "DỪNG" và báo cáo.
2. Không làm việc thuộc nhóm "Bỏ" (§1.2). Muốn thêm việc thì hỏi trước.
3. Không đoán các điểm "CẦN XÁC MINH": kiểm tra bằng lệnh hoặc tài liệu, ghi vào docs/decisions.md.
4. Không dùng dịch vụ ngoài lúc chạy (không Gemini, không OpenAI, không khóa API).
   Chỉ được truy cập Internet ở bước download-models.
5. Không commit: data/, models/, index/, .cache/, var/, .env, kết quả chạy lớn, khóa hoặc token.
6. Mọi số liệu trong tài liệu và báo cáo phải sinh từ results/. Không tự điền hay làm tròn.
7. Mượn mã từ repo khác chỉ khi giấy phép cho phép; ghi vào docs/third_party.md.
8. Commit nhỏ, message dạng `T07: ...`; chạy `make lint` và `make test` trước mỗi commit.
9. Cuối mỗi ngày báo cáo: việc đã làm, Acceptance đạt hay chưa, vấn đề, câu hỏi cho chủ đồ án.
10. Không xóa hay ghi đè file ngoài thư mục repo; không chạy lệnh phá hủy
    (rm -rf, docker system prune) trừ khi được yêu cầu.