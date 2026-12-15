import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ConversationSummary, MessageRecord } from "./api/types";
import { App } from "./App";
import { stopStreaming } from "./hooks/chatStream";
import { useChatStore } from "./state/chatStore";

const api = vi.hoisted(() => ({
  createConversation: vi.fn(),
  deleteConversation: vi.fn(),
  getConfig: vi.fn(),
  getConversation: vi.fn(),
  getHealth: vi.fn(),
  listConversations: vi.fn(),
  openChatStream: vi.fn(),
  renameConversation: vi.fn(),
}));

vi.mock("./api/client", () => api);

const conversationA: ConversationSummary = {
  id: "conversation-a",
  title: "Hội thoại A",
  mode: "qa",
  created_at: "2026-12-15T00:00:00Z",
  updated_at: "2026-12-15T00:00:00Z",
};
const conversationB: ConversationSummary = {
  ...conversationA,
  id: "conversation-b",
  title: "Hội thoại B",
};
const emptyConversation: ConversationSummary = {
  ...conversationA,
  id: "conversation-empty",
  title: "Cuộc trò chuyện mới",
  message_count: 0,
};
const userOnlyConversation: ConversationSummary = {
  ...conversationA,
  id: "conversation-user-only",
  title: "Câu hỏi chưa có câu trả lời",
  message_count: 1,
};
const serverUserMessage: MessageRecord = {
  id: "user-a",
  role: "user",
  content: "Câu hỏi từ A",
};

function fakeSseResponse() {
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  let closed = false;
  const body = new ReadableStream<Uint8Array>({
    start(value) {
      controller = value;
    },
    cancel() {
      closed = true;
    },
  });
  const encoder = new TextEncoder();
  return {
    response: new Response(body),
    emit(event: string, data: unknown) {
      controller.enqueue(
        encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`),
      );
    },
    close() {
      if (!closed) {
        closed = true;
        controller.close();
      }
    },
  };
}

function finalEvent(answer: string) {
  return {
    answer,
    citations: [],
    rejected: false,
    reason: null,
    truncated: false,
    timings: {},
    response_mode: "generated",
  };
}

describe("App conversation streaming", () => {
  beforeEach(() => {
    stopStreaming("conversation-a");
    stopStreaming("conversation-b");
    useChatStore.setState({
      conversations: [],
      activeId: null,
      activeSelectionRevision: 0,
      messages: {},
    });
    vi.clearAllMocks();

    api.getConfig.mockResolvedValue({
      profile: "cpu",
      model: "fake",
      gguf_file: null,
      corpus_label: "small",
      snapshot_year: 2021,
      suggestions: [],
    });
    api.getHealth.mockResolvedValue({
      status: "degraded",
      index: "loaded",
      llm: "down",
    });
    api.listConversations.mockResolvedValue([conversationA, conversationB]);
    api.createConversation.mockResolvedValue(conversationA);
    api.deleteConversation.mockResolvedValue(undefined);
    api.renameConversation.mockResolvedValue(conversationA);
    api.getConversation.mockImplementation(async (id: string) => ({
      ...(id === conversationA.id ? conversationA : conversationB),
      messages: id === conversationA.id && api.openChatStream.mock.calls.length > 0
        ? [serverUserMessage]
        : [],
    }));
  });

  it("keeps new chats unsaved until the first valid prompt is sent", async () => {
    const user = userEvent.setup();
    render(<App />);

    await screen.findByRole("heading", { name: "Bạn cần tra cứu quy định nào?" });
    expect(api.createConversation).not.toHaveBeenCalled();

    const newChat = screen.getByRole("button", { name: "Cuộc trò chuyện mới" });
    for (let count = 0; count < 10; count += 1) {
      await user.click(newChat);
    }
    await user.type(screen.getByRole("textbox", { name: "Câu hỏi của bạn" }), "Bản nháp chưa gửi");

    expect(api.createConversation).not.toHaveBeenCalled();
    expect(api.openChatStream).not.toHaveBeenCalled();
  });

  it("creates one conversation on the first prompt and reuses its ID", async () => {
    const user = userEvent.setup();
    const firstStream = fakeSseResponse();
    const secondStream = fakeSseResponse();
    api.openChatStream
      .mockResolvedValueOnce(firstStream.response)
      .mockResolvedValueOnce(secondStream.response);
    let firstPromptSent = false;
    const newConversation: ConversationSummary = {
      ...conversationA,
      id: "conversation-new",
      title: "Câu hỏi đầu tiên",
      message_count: 1,
    };
    api.listConversations.mockImplementation(async () =>
      firstPromptSent ? [newConversation, conversationA, conversationB] : [conversationA, conversationB],
    );
    render(<App />);

    await user.type(screen.getByRole("textbox", { name: "Câu hỏi của bạn" }), "Câu hỏi đầu tiên");
    const form = screen.getByRole("form", { name: "Gửi câu hỏi" });
    fireEvent.submit(form);
    fireEvent.submit(form);
    await waitFor(() => expect(api.openChatStream).toHaveBeenCalledOnce());
    expect(api.openChatStream.mock.calls[0][0]).toBeNull();
    expect(api.createConversation).not.toHaveBeenCalled();

    firstPromptSent = true;
    act(() => {
      firstStream.emit("meta", {
        conversation_id: newConversation.id,
        user_message_id: "new-user-1",
        assistant_message_id: "new-assistant-1",
      });
      firstStream.emit("final", finalEvent("Đã tìm thấy nguồn."));
      firstStream.close();
    });
    await waitFor(() => expect(useChatStore.getState().activeId).toBe(newConversation.id));

    await user.type(screen.getByRole("textbox", { name: "Câu hỏi của bạn" }), "Câu hỏi tiếp theo");
    fireEvent.submit(form);
    await waitFor(() => expect(api.openChatStream).toHaveBeenCalledTimes(2));
    expect(api.openChatStream.mock.calls[1][0]).toBe(newConversation.id);
    act(() => {
      secondStream.emit("meta", {
        conversation_id: newConversation.id,
        user_message_id: "new-user-2",
        assistant_message_id: "new-assistant-2",
      });
      secondStream.emit("final", finalEvent("Đã tìm thấy nguồn."));
      secondStream.close();
    });
  });

  it("hides only empty conversations and keeps user-only history visible", async () => {
    api.listConversations.mockResolvedValue([emptyConversation, userOnlyConversation]);
    render(<App />);

    expect(await screen.findByRole("button", { name: /^Câu hỏi chưa có câu trả lời$/ })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /^Cuộc trò chuyện mới$/ })).toHaveLength(1);
  });

  it("restores notices, response mode, sources, and timings from history metadata", async () => {
    const source = {
      n: 1,
      law_id: "01/2021/nd-cp",
      article_id: "2",
      title: "Điều khoản",
      text: "Nội dung điều khoản.",
      score: 0.9,
      rank: 1,
      law_year: 2021,
    };
    api.getConversation.mockImplementation(async (id: string) => ({
      ...(id === conversationA.id ? conversationA : conversationB),
      messages: id === conversationA.id
        ? [
            serverUserMessage,
            {
              id: "assistant-a",
              role: "assistant" as const,
              content: "Đã tìm thấy nguồn [1].",
              sources: [source],
              citations: [],
              rejected: false,
              truncated: false,
              trace: {
                response_mode: "search_fallback",
                completion_state: "completed",
                reason: "search_mode",
                notices: [
                  {
                    code: "llm_unavailable",
                    message: "Mô hình ngôn ngữ chưa sẵn sàng; đang dùng tìm kiếm.",
                  },
                ],
                timings: { retrieve_ms: 2.52, rerank_ms: 0, total_ms: 78.48 },
              },
            },
          ]
        : [],
    }));
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole("button", { name: /^Hội thoại A$/ }));
    expect(await screen.findByText("Mô hình ngôn ngữ chưa sẵn sàng; đang dùng tìm kiếm.")).toBeInTheDocument();
    expect(screen.getByText("Tìm kiếm thay thế do mô hình ngôn ngữ chưa sẵn sàng")).toBeInTheDocument();
    expect(screen.getByText("Truy xuất điều luật: 2,52 ms")).toBeInTheDocument();
    expect(screen.getByText("Xếp hạng lại kết quả: 0,00 ms")).toBeInTheDocument();
    expect(screen.getByText("Tổng thời gian xử lý: 78,48 ms")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Mở nguồn Điều 2" }));
    expect(screen.getByRole("complementary", { name: "Nguồn trích dẫn" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Đóng" }));

    await user.click(screen.getByRole("button", { name: /^Hội thoại B$/ }));
    await user.click(screen.getByRole("button", { name: /^Hội thoại A$/ }));
    expect(await screen.findByText("Mô hình ngôn ngữ chưa sẵn sàng; đang dùng tìm kiếm.")).toBeInTheDocument();
    expect(screen.getByText("Tổng thời gian xử lý: 78,48 ms")).toBeInTheDocument();
  });

  it("preserves A's live message while switching A → B → A before the SSE final", async () => {
    const user = userEvent.setup();
    const stream = fakeSseResponse();
    api.openChatStream.mockResolvedValue(stream.response);
    render(<App />);

    await user.click(await screen.findByRole("button", { name: /^Hội thoại A$/ }));
    await user.type(screen.getByRole("textbox", { name: "Câu hỏi của bạn" }), "Câu hỏi từ A");
    await user.keyboard("{Enter}");
    await waitFor(() => expect(api.openChatStream).toHaveBeenCalledOnce());

    act(() => {
      stream.emit("meta", {
        conversation_id: conversationA.id,
        user_message_id: serverUserMessage.id,
        assistant_message_id: "assistant-a",
      });
    });
    await waitFor(() =>
      expect(useChatStore.getState().messages[conversationA.id]).toHaveLength(2),
    );
    act(() => stream.emit("token", { text: "Phần đầu" }));
    await waitFor(() =>
      expect(useChatStore.getState().messages[conversationA.id][1].content).toBe("Phần đầu"),
    );

    try {
      await user.click(screen.getByRole("button", { name: /^Hội thoại B$/ }));
      await waitFor(() => expect(useChatStore.getState().activeId).toBe(conversationB.id));
      expect(useChatStore.getState().messages[conversationB.id] ?? []).toHaveLength(0);

      await user.click(screen.getByRole("button", { name: /^Câu hỏi từ A$/ }));
      await waitFor(() =>
        expect(useChatStore.getState().activeId).toBe(conversationA.id),
      );
      await waitFor(() =>
        expect(useChatStore.getState().messages[conversationA.id]).toHaveLength(2),
      );
      expect(useChatStore.getState().messages[conversationA.id][1].content).toBe("Phần đầu");

      act(() => {
        stream.emit("token", { text: " tiếp" });
        stream.emit("final", finalEvent("Phần đầu tiếp"));
        stream.close();
      });
      await waitFor(() => expect(useChatStore.getState().messages[conversationA.id][1].streaming).toBe(false));

      const messagesA = useChatStore.getState().messages[conversationA.id];
      expect(messagesA).toHaveLength(2);
      expect(messagesA.map((message) => message.id)).toEqual(["user-a", "assistant-a"]);
      expect(messagesA[1].content).toBe("Phần đầu tiếp");
      expect(useChatStore.getState().messages[conversationB.id] ?? []).toHaveLength(0);
      expect(screen.getByText("Phần đầu tiếp")).toBeInTheDocument();
    } finally {
      if (useChatStore.getState().messages[conversationA.id]?.[1]?.streaming) {
        stopStreaming(conversationA.id);
        stream.close();
      }
    }
  });

  it("marks the in-flight assistant message truncated when stopped", async () => {
    const user = userEvent.setup();
    const stream = fakeSseResponse();
    api.openChatStream.mockResolvedValue(stream.response);
    render(<App />);

    await user.click(await screen.findByRole("button", { name: /^Hội thoại A$/ }));
    await user.type(screen.getByRole("textbox", { name: "Câu hỏi của bạn" }), "Câu hỏi từ A");
    await user.keyboard("{Enter}");
    await waitFor(() => expect(api.openChatStream).toHaveBeenCalledOnce());
    act(() => {
      stream.emit("meta", {
        conversation_id: conversationA.id,
        user_message_id: serverUserMessage.id,
        assistant_message_id: "assistant-a",
      });
    });
    await waitFor(() =>
      expect(useChatStore.getState().messages[conversationA.id]).toHaveLength(2),
    );
    act(() => stream.emit("token", { text: "Phần đã sinh" }));
    await waitFor(() =>
      expect(useChatStore.getState().messages[conversationA.id][1].content).toBe("Phần đã sinh"),
    );

    await user.click(screen.getByRole("button", { name: "Dừng tạo câu trả lời" }));
    await waitFor(() =>
      expect(useChatStore.getState().messages[conversationA.id][1]).toMatchObject({
        content: "Phần đã sinh",
        truncated: true,
        streaming: false,
      }),
    );
    expect(useChatStore.getState().messages[conversationA.id]).toHaveLength(2);
  });

  it("opens and closes the mobile conversation sidebar with explicit controls", async () => {
    const user = userEvent.setup();
    render(<App />);
    const openButton = await screen.findByRole("button", { name: "Mở danh sách hội thoại" });

    await user.click(openButton);
    expect(openButton).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("complementary", { name: "Danh sách hội thoại" })).toHaveAttribute(
      "data-open",
      "true",
    );

    await user.click(screen.getAllByRole("button", { name: "Đóng danh sách hội thoại" })[1]);
    expect(screen.getByRole("complementary", { name: "Danh sách hội thoại" })).toHaveAttribute(
      "data-open",
      "false",
    );
  });

  it("collapses and reopens the desktop sidebar without losing the draft", async () => {
    const user = userEvent.setup();
    render(<App />);
    const input = await screen.findByRole("textbox", { name: "Câu hỏi của bạn" });
    await user.type(input, "Bản nháp còn nguyên");

    const toggle = screen.getByRole("button", { name: "Thu gọn danh sách hội thoại" });
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(document.querySelector(".app-shell")).toHaveClass("app-shell--sidebar-collapsed");
    expect(input).toHaveValue("Bản nháp còn nguyên");

    await user.click(screen.getByRole("button", { name: "Mở danh sách hội thoại trên máy tính" }));
    expect(screen.getByRole("button", { name: "Thu gọn danh sách hội thoại" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(input).toHaveValue("Bản nháp còn nguyên");
  });
});
