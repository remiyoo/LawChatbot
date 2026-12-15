export const vi = {
  app: {
    title: "Trợ lý hỏi đáp pháp luật",
    model: "Trợ lý pháp luật",
    corpus: "Dữ liệu",
    snapshot: "Dữ liệu đến năm",
  },
  composer: {
    label: "Gửi câu hỏi",
    placeholder: "Nhập câu hỏi về văn bản pháp luật",
    send: "Gửi câu hỏi",
    stop: "Dừng tạo câu trả lời",
    modeQa: "Hỏi đáp",
    modeSearch: "Chỉ tìm điều luật",
  },
  sidebar: {
    title: "Lịch sử",
    new: "Cuộc trò chuyện mới",
    empty: "Chưa có cuộc trò chuyện nào. Đặt câu hỏi đầu tiên để bắt đầu.",
  },
  process: {
    title: "Quá trình xử lý",
    running: "Đang xử lý câu hỏi...",
    steps: {
      analyze: "Phân tích yêu cầu",
      queued: "Chờ xử lý",
      retrieve: "Truy xuất điều luật",
      rerank: "Xếp hạng lại kết quả",
      generate: "Tạo câu trả lời",
    },
    progress: {
      start: "Đang thực hiện",
      done: "Hoàn tất",
    },
    timings: {
      analyze_ms: "Phân tích yêu cầu",
      retrieve_ms: "Truy xuất điều luật",
      rerank_ms: "Xếp hạng lại kết quả",
      generate_ms: "Tạo câu trả lời",
      total_ms: "Tổng thời gian xử lý",
    },
    responseModes: {
      retrieval_only: "Chỉ truy xuất điều luật",
      search_fallback: "Tìm kiếm thay thế do mô hình ngôn ngữ chưa sẵn sàng",
      generated: "Câu trả lời từ mô hình ngôn ngữ",
    },
    failed: "Không thể hoàn tất yêu cầu. Bạn có thể thử lại.",
  },
  sources: {
    title: "Nguồn",
    cited: "Đã trích dẫn",
  },
  reject: {
    text: "Không tìm thấy căn cứ trong các văn bản hiện có. Hãy nêu rõ tên luật, hoặc chuyển sang chế độ Chỉ tìm điều luật.",
  },
  banner: {
    llmDown: "Mô hình ngôn ngữ chưa sẵn sàng. Đang dùng chế độ Chỉ tìm điều luật.",
    noIndex: "Chưa có chỉ mục. Chạy `python tasks.py index --corpus-size small` rồi tải lại trang.",
  },
  disclaimer:
    "Chỉ để tham khảo, không phải tư vấn pháp lý. Dữ liệu là bản chụp năm {year} và có thể đã thay đổi.",
} as const;
