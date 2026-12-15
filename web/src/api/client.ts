import type {
  AppConfig,
  ChatMode,
  ConversationRecord,
  ConversationSummary,
  HealthStatus,
} from "./types";

const API_BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const body = await response.text();
    throw new Error(body || `API request failed (${response.status}).`);
  }
  return (await response.json()) as T;
}

export function getConfig(): Promise<AppConfig> {
  return request<AppConfig>("/config");
}

export function getHealth(): Promise<HealthStatus> {
  return request<HealthStatus>("/health");
}

export function listConversations(): Promise<ConversationSummary[]> {
  return request<ConversationSummary[]>("/conversations");
}

export function getConversation(id: string): Promise<ConversationRecord> {
  return request<ConversationRecord>(`/conversations/${encodeURIComponent(id)}`);
}

export function createConversation(): Promise<ConversationSummary> {
  return request<ConversationSummary>("/conversations", {
    method: "POST",
    body: JSON.stringify({ mode: "qa" }),
  });
}

export function renameConversation(id: string, title: string): Promise<ConversationSummary> {
  return request<ConversationSummary>(`/conversations/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify({ title }),
  });
}

export function deleteConversation(id: string): Promise<void> {
  return fetch(`${API_BASE}/conversations/${encodeURIComponent(id)}`, { method: "DELETE" }).then(
    async (response) => {
      if (!response.ok) {
        const body = await response.text();
        throw new Error(body || `API request failed (${response.status}).`);
      }
    },
  );
}

export function openChatStream(
  conversationId: string | null,
  message: string,
  mode: ChatMode,
  signal: AbortSignal,
): Promise<Response> {
  return fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      conversation_id: conversationId,
      message,
      mode: mode === "auto" ? "qa" : "search",
    }),
    signal,
  });
}
