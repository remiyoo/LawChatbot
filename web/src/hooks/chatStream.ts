import { openChatStream, listConversations } from "../api/client";
import { parseEventData, parseSSE } from "../api/sse";
import type {
  ArticleSource,
  ChatMode,
  ConversationSummary,
  MessageRecord,
  StreamFinal,
  StreamMeta,
} from "../api/types";
import { useChatStore } from "../state/chatStore";

const activeRequests = new Map<string, AbortController>();

function requestKey(conversationId: string | null): string {
  return conversationId ?? "__new_conversation__";
}

export function isStreaming(conversationId: string | null): boolean {
  return activeRequests.has(requestKey(conversationId));
}

export function stopStreaming(conversationId: string | null): void {
  activeRequests.get(requestKey(conversationId))?.abort();
}

export async function sendChat(
  conversationId: string | null,
  message: string,
  mode: ChatMode,
  onError: (error: Error) => void,
): Promise<void> {
  const key = requestKey(conversationId);
  if (activeRequests.has(key)) return;

  const controller = new AbortController();
  activeRequests.set(key, controller);
  let targetId = conversationId;
  let assistantId: string | null = null;
  let streamedText = "";
  let receivedFinal = false;
  let notices: Array<{ code: string; message: string }> = [];
  const selectionRevisionAtStart = useChatStore.getState().activeSelectionRevision;
  try {
    const response = await openChatStream(conversationId, message, mode, controller.signal);
    if (!response.ok) {
      const errorText = await response.text();
      throw new Error(errorText || `Yêu cầu thất bại (${response.status}).`);
    }
    if (!response.body) throw new Error("API không mở được luồng trả lời.");

    for await (const event of parseSSE(response.body, controller.signal)) {
      if (event.event === "meta") {
        const meta = parseEventData<StreamMeta>(event);
        targetId = meta.conversation_id;
        assistantId = meta.assistant_message_id;
        if (key !== requestKey(targetId)) {
          activeRequests.delete(key);
          activeRequests.set(requestKey(targetId), controller);
        }
        if (
          useChatStore.getState().activeSelectionRevision === selectionRevisionAtStart
        ) {
          useChatStore.getState().setActiveId(targetId);
        }
        const summary: ConversationSummary = {
          id: targetId,
          title: message.slice(0, 80),
          mode,
          message_count: 1,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        };
        useChatStore.getState().upsertConversation(summary);
        const userRecord: MessageRecord = {
          id: meta.user_message_id,
          role: "user",
          content: message,
          mode,
        };
        const assistantRecord: MessageRecord = {
          id: meta.assistant_message_id,
          role: "assistant",
          content: "",
          mode,
          sources: [],
          citations: [],
          notices: [],
          statuses: [],
          streaming: true,
        };
        useChatStore.getState().addMessage(targetId, userRecord);
        useChatStore.getState().addMessage(targetId, assistantRecord);
      } else if (event.event === "status" && targetId && assistantId) {
        const status = parseEventData<{ step: string; state: string; ms?: number }>(event);
        useChatStore.getState().updateMessage(targetId, assistantId, (record) => ({
          ...record,
          statuses: [
            ...(record.statuses ?? []),
            { step: status.step, state: status.state, elapsed_ms: status.ms },
          ],
        }));
      } else if (event.event === "sources" && targetId && assistantId) {
        const payload = parseEventData<{ items: ArticleSource[] }>(event);
        useChatStore.getState().updateMessage(targetId, assistantId, (record) => ({
          ...record,
          sources: payload.items,
        }));
      } else if (event.event === "token" && targetId && assistantId) {
        const payload = parseEventData<{ text: string }>(event);
        streamedText += payload.text;
        useChatStore.getState().updateMessage(targetId, assistantId, (record) => ({
          ...record,
          content: streamedText,
        }));
      } else if (event.event === "notice" && targetId && assistantId) {
        const payload = parseEventData<{ code: string; message: string }>(event);
        notices = [...notices, payload];
        useChatStore.getState().updateMessage(targetId, assistantId, (record) => ({
          ...record,
          notices: [...(record.notices ?? []), payload.message],
        }));
      } else if (event.event === "final" && targetId && assistantId) {
        const final = parseEventData<StreamFinal>(event);
        receivedFinal = true;
        useChatStore.getState().updateMessage(targetId, assistantId, (record) => ({
          ...record,
          content: final.answer || streamedText,
          citations: final.citations,
          rejected: final.rejected,
          rejection_reason: final.reason,
          truncated: final.truncated,
          streaming: false,
          trace: {
            timings: final.timings,
            response_mode:
              final.response_mode ??
              (mode === "search"
                ? "retrieval_only"
                : (record.notices?.length ?? 0) > 0
                  ? "search_fallback"
                  : "generated"),
            reason: final.reason,
            notices,
            completion_state: final.truncated ? "cancelled" : "completed",
          },
        }));
      } else if (event.event === "error") {
        const payload = parseEventData<{ message?: string }>(event);
        throw new Error(payload.message || "Có lỗi khi nhận câu trả lời.");
      }
    }

    if (!receivedFinal && targetId && assistantId) {
      useChatStore.getState().updateMessage(targetId, assistantId, (record) => ({
        ...record,
        truncated: true,
        streaming: false,
        trace: { ...record.trace, completion_state: "failed" },
      }));
    }
  } catch (error) {
    const wasAborted = controller.signal.aborted;
    if (wasAborted && targetId && assistantId) {
      useChatStore.getState().updateMessage(targetId, assistantId, (record) => ({
        ...record,
        truncated: true,
        streaming: false,
        trace: { ...record.trace, completion_state: "cancelled" },
      }));
    } else {
      onError(error instanceof Error ? error : new Error(String(error)));
      if (targetId && assistantId) {
        useChatStore.getState().updateMessage(targetId, assistantId, (record) => ({
          ...record,
          error: error instanceof Error ? error.message : String(error),
          streaming: false,
          trace: { ...record.trace, completion_state: "failed" },
        }));
      }
    }
  } finally {
    activeRequests.delete(key);
    if (targetId) activeRequests.delete(requestKey(targetId));
    if (targetId) {
      try {
        const conversations = await listConversations();
        useChatStore.getState().setConversations(conversations);
      } catch (error) {
        onError(error instanceof Error ? error : new Error(String(error)));
      }
    }
  }
}
