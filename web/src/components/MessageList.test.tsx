import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { MessageRecord } from "../api/types";
import { MessageList } from "./MessageList";

describe("MessageList processing details", () => {
  it("does not render a stray zero for empty notices, statuses, or sources", () => {
    const message: MessageRecord = {
      id: "assistant-empty",
      role: "assistant",
      content: "Câu trả lời.",
      notices: [],
      statuses: [],
      sources: [],
    };
    const { container } = render(<MessageList messages={[message]} onCitation={vi.fn()} />);

    expect(container.textContent).not.toMatch(/(?:^|\s)0(?:\s|$)/);
    expect(screen.queryByText("Quá trình xử lý")).not.toBeInTheDocument();
  });

  it("labels measured processing data in Vietnamese and preserves meaningful zero timings", () => {
    const message: MessageRecord = {
      id: "assistant-zero",
      role: "assistant",
      content: "Đã tìm thấy nguồn.",
      sources: [],
      trace: {
        response_mode: "retrieval_only",
        completion_state: "completed",
        timings: { retrieve_ms: 2.52, rerank_ms: 0, total_ms: 78.48 },
      },
    };
    render(<MessageList messages={[message]} onCitation={vi.fn()} />);

    expect(screen.getByText("Chỉ truy xuất điều luật")).toBeInTheDocument();
    expect(screen.getByText("Truy xuất điều luật: 2,52 ms")).toBeInTheDocument();
    expect(screen.getByText("Xếp hạng lại kết quả: 0,00 ms")).toBeInTheDocument();
    expect(screen.getByText("Tổng thời gian xử lý: 78,48 ms")).toBeInTheDocument();
    expect(screen.queryByText(/retrieve_ms|rerank_ms|total_ms/)).not.toBeInTheDocument();
  });
  it("does not render numeric zero from persisted message flags", () => {
  const messages = [
    {
      id: "user-zero",
      role: "user",
      content: "Câu hỏi.",
      truncated: 0,
      streaming: 0,
    },
    {
      id: "assistant-zero-flags",
      role: "assistant",
      content: "Câu trả lời.",
      truncated: 0,
      streaming: 0,
      notices: ["Thông báo thử nghiệm."],
      trace: {
        response_mode: "retrieval_only",
        completion_state: "completed",
      },
    },
  ] as unknown as MessageRecord[];

  const { container } = render(
    <MessageList messages={messages} onCitation={vi.fn()} />
  );

  expect(container.textContent).not.toContain("0");
  });
});
