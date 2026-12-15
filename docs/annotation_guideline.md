# Hướng dẫn duyệt hội thoại ứng viên

Đây là bộ dữ liệu bán tự động, quy mô nhỏ, dùng để so sánh cấu hình; không đại diện cho mọi cách hỏi. Bộ ứng viên hiện tại được chủ đồ án cung cấp với provenance khai báo ChatGPT GPT-6.2. Đây là provenance tự khai báo trong artifact; không suy ra rằng lượt tích hợp này đã gọi dịch vụ LLM.

## Kiểm tra trước khi duyệt

- Dùng `python scripts/validate_conversations.py`; chỉ duyệt sau khi toàn bộ kiểm tra schema, source qid, split, gold, OOS, filter và provenance không có lỗi.
- Dev chỉ lấy câu pháp luật từ `questions_pool_in_small.jsonl`; test chỉ lấy từ `questions_test300.jsonl`. OOS dev thuộc `oos_cal`, OOS test thuộc `oos_eval`. Không đổi source qid hoặc gold label bằng tay.
- Mỗi ứng viên phải có đúng bốn lượt theo thứ tự `standalone`, `follow_up`, `topic_switch`, `out_of_scope`. Kiểm tra sự phụ thuộc ngữ cảnh của follow-up, chủ đề thực sự đổi ở lượt ba và câu ngoài phạm vi ở lượt bốn.

## Giữ

- Câu nối tiếp cần ngữ cảnh của lượt trước và vẫn khớp với nhãn của câu độc lập gốc.
- Các lượt đổi chủ đề, ngoài phạm vi và hỏi về nguồn có đúng kiểu lượt trong dữ liệu.
- Không có thông tin cá nhân, số hiệu luật tự sinh hoặc nội dung pháp lý không có trong nguồn.

## Sửa

- Chỉ sửa câu chữ để tiếng Việt tự nhiên hơn mà không đổi ý định hoặc nhãn.
- Chỉ sửa câu follow-up bằng `e`; không sửa standalone, source qid hoặc gold labels.
- Ghi chú lý do sửa; giữ nguyên provenance sinh tự động và không xóa dấu vết ứng viên gốc.

## Bỏ

- Câu nối tiếp có thể hiểu độc lập mà không cần ngữ cảnh, sai nhãn, lặp lượt trước hoặc thêm sự kiện pháp lý không có căn cứ.
- Câu có số hiệu văn bản, tên luật do mô hình tự thêm, thông tin cá nhân hoặc nội dung không an toàn.
- Ghi lý do loại bằng `d`. `s` chỉ bỏ qua để xem sau, không phải là chấp nhận hay loại.

Không sử dụng test300 để điều chỉnh prompt, bộ lọc hay tham số. Chỉ duyệt nội dung theo tiêu chí đã đóng băng.

## Lưu tiến độ và xuất bản

- Công cụ `scripts/review_conversations.py` chạy trên host bằng Anaconda `vsc_py_env`; `a` chấp nhận, `e` sửa follow-up, `d` loại, `s` bỏ qua, `q` lưu và thoát.
- Tiến độ được lưu riêng ở `results/conversation_review_progress.json`, gắn với SHA-256 của file ứng viên để từ chối resume trên dataset đã thay đổi. Lý do sửa/loại được giữ trong tiến độ.
- Công cụ không tự đánh dấu đã duyệt. Chỉ khi người duyệt chấp nhận đủ 6 dev và 14 test mới xuất `data/processed/conversations.jsonl`; file ứng viên gốc không bị sửa.

## Trạng thái bộ dữ liệu đã đóng băng

- Bộ final hiện tại đã được chấp nhận qua tiến độ review và được giữ nguyên tại `data/processed/conversations.jsonl`. Counts, split, SHA-256, đối chiếu candidate và kết quả kiểm tra protected files nằm trong `results/t14_final_dataset_freeze.json`.
- Candidate chỉ khai báo provenance ChatGPT GPT-6.2; provenance không chứng minh độc lập lịch sử gọi dịch vụ. Không có LLM local hoặc API LLM nào được gọi trong lượt tích hợp và nghiệm thu giao diện.
- Đối chiếu final với candidate chỉ cho phép metadata review; không ghi nhận sửa follow-up hay loại hội thoại. Muốn thay đổi nội dung/gold hoặc tạo phiên bản mới phải có phê duyệt và review riêng.
- Bộ nhỏ này dùng so sánh cấu hình, không đại diện cho mọi cách hỏi. Tính phụ thuộc ngữ cảnh của follow-up được xem xét định tính, chưa được đo định lượng.
