# Hướng dẫn duyệt hội thoại ứng viên

Đây là bộ dữ liệu bán tự động, quy mô nhỏ, dùng để so sánh cấu hình; không đại diện cho mọi cách hỏi.

## Giữ

- Câu nối tiếp cần ngữ cảnh của lượt trước và vẫn khớp với nhãn của câu độc lập gốc.
- Các lượt đổi chủ đề, ngoài phạm vi và hỏi về nguồn có đúng kiểu lượt trong dữ liệu.
- Không có thông tin cá nhân, số hiệu luật tự sinh hoặc nội dung pháp lý không có trong nguồn.

## Sửa

- Chỉ sửa câu chữ để tiếng Việt tự nhiên hơn mà không đổi ý định hoặc nhãn.
- Ghi chú lý do sửa và giữ nguyên provenance sinh tự động.

## Bỏ

- Câu nối tiếp có thể hiểu độc lập mà không cần ngữ cảnh, sai nhãn, lặp lượt trước hoặc thêm sự kiện pháp lý không có căn cứ.
- Câu có số hiệu văn bản, tên luật do mô hình tự thêm, thông tin cá nhân hoặc nội dung không an toàn.

Không sử dụng test300 để điều chỉnh prompt, bộ lọc hay tham số. Chỉ duyệt nội dung theo tiêu chí đã đóng băng.
