import { create } from "zustand";
import type { ConversationSummary, MessageRecord } from "../api/types";

interface ChatState {
  conversations: ConversationSummary[];
  activeId: string | null;
  activeSelectionRevision: number;
  messages: Record<string, MessageRecord[]>;
  setConversations: (conversations: ConversationSummary[]) => void;
  upsertConversation: (conversation: ConversationSummary) => void;
  removeConversation: (id: string) => void;
  setActiveId: (id: string | null) => void;
  setMessages: (id: string, messages: MessageRecord[]) => void;
  addMessage: (id: string, message: MessageRecord) => void;
  updateMessage: (id: string, messageId: string, update: (message: MessageRecord) => MessageRecord) => void;
}

export const useChatStore = create<ChatState>((set) => ({
  conversations: [],
  activeId: null,
  activeSelectionRevision: 0,
  messages: {},
  setConversations: (conversations) => set({ conversations }),
  upsertConversation: (conversation) =>
    set((state) => ({
      conversations: [
        conversation,
        ...state.conversations.filter((item) => item.id !== conversation.id),
      ],
    })),
  removeConversation: (id) =>
    set((state) => {
      const messages = { ...state.messages };
      delete messages[id];
      return {
        messages,
        conversations: state.conversations.filter((item) => item.id !== id),
        activeId: state.activeId === id ? null : state.activeId,
      };
    }),
  setActiveId: (activeId) =>
    set((state) => ({
      activeId,
      activeSelectionRevision: state.activeSelectionRevision + 1,
    })),
  setMessages: (id, messages) =>
    set((state) => ({ messages: { ...state.messages, [id]: messages } })),
  addMessage: (id, message) =>
    set((state) => ({
      messages: {
        ...state.messages,
        [id]: [...(state.messages[id] ?? []), message],
      },
    })),
  updateMessage: (id, messageId, update) =>
    set((state) => ({
      messages: {
        ...state.messages,
        [id]: (state.messages[id] ?? []).map((message) =>
          message.id === messageId ? update(message) : message,
        ),
      },
    })),
}));
