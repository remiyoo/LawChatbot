# Ứng viên câu hỏi gợi ý màn hình chào

Các câu được chọn từ `data/processed/questions_pool_in_small.jsonl`; nhãn và loại văn bản đối chiếu với `data/small/articles.jsonl`. Không câu nào chứa từ "phạt". Chưa chạy pipeline generation do chưa được phép khởi động LLM thật; vì vậy cột acceptance dưới đây là **PENDING**, không phải đạt. Bốn câu đầu đang được dùng tạm trong `/api/config`, chưa được xác nhận chất lượng câu trả lời.

| # | qid | Câu hỏi | Nhãn điều luật | Loại văn bản | Có trong top-3 | Trích dẫn đúng | Bịa | Trạng thái |
|---:|---|---|---|---|---|---|---|---|
| 1 | `00173eabc26fe36c519a55d102712770` | Thời gian khóa học và thời gian tổ chức giảng dạy từ xa trình độ cao đẳng được quy định như thế nào? | 33/2018/TT-BLĐTBXH, Điều 7 | TT-BLĐTBXH | PENDING | PENDING | PENDING | Tạm dùng; chưa qua generation |
| 2 | `00c70a6019962d51d32d96622daa64b6` | Thời gian tạm trú là 02 tháng thì có được đi bầu cử Đại biểu HĐND cấp huyện nơi tạm trú không? | 85/2015/QH13, Điều 29 | QH13 | PENDING | PENDING | PENDING | Tạm dùng; chưa qua generation |
| 3 | `00c7583140aad533cb7d0d5a0dac9155` | Quy mô hội chợ, triển lãm quốc tế tại Việt Nam cho sản phẩm của doanh nghiệp nước ngoài có nhu cầu nhập khẩu từ Việt Nam được quy định như thế nào ạ? | 11/2019/TT-BCT, Điều 7 | TT-BCT | PENDING | PENDING | PENDING | Tạm dùng; chưa qua generation |
| 4 | `0149d1b9a046fdbd30155b6eb49f0a68` | Báo cáo thực hiện dịch vụ công ích thủy lợi theo phương thức đặt hàng là như thế nào? | 96/2018/NĐ-CP, Điều 19 | NĐ-CP | PENDING | PENDING | PENDING | Tạm dùng; chưa qua generation |
| 5 | `01c83de6fe6a0edc59718b2d0bf212e5` | Yêu cầu về nội dung, phương pháp giáo dục từ 01/7/2020 được quy định như thế nào? | 43/2019/QH14, Điều 7 | QH14 | PENDING | PENDING | PENDING | Chờ kiểm chứng |
| 6 | `0202f4503f734361cede3c679872b2cc` | Nội dung và mức chi xây dựng và hoàn thiện cơ chế chính sách hỗ trợ học sinh, sinh viên khởi nghiệp được quy định như thế nào? | 126/2018/TT-BTC, Điều 8 | TT-BTC | PENDING | PENDING | PENDING | Chờ kiểm chứng |
| 7 | `02a0f8f38d832b429f2cabf6ef2c7f04` | Các tố cáo xuất phát từ khiếu nại tại Tòa án phải có các điều kiện gì để được thụ lý theo quy định mới? | 01/2020/TT-TANDTC, Điều 27 | TT-TANDTC | PENDING | PENDING | PENDING | Chờ kiểm chứng |
| 8 | `0415afab2730904f2da87964ad72fedf` | Quy định về thời hiệu xử lý kỷ luật trong quốc phòng được quy định như thế nào? | 16/2020/TT-BQP, Điều 43 | TT-BQP | PENDING | PENDING | PENDING | Chờ kiểm chứng |

Chủ đồ án chọn bốn câu chính thức sau khi có kết quả kiểm thử pipeline thật.
