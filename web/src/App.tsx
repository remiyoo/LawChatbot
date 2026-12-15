import { Menu, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import {
  deleteConversation,
  getConfig,
  getConversation,
  getHealth,
  listConversations,
  renameConversation,
} from "./api/client";
import type { AppConfig, ArticleSource, ChatMode, Citation, ConversationSummary, HealthStatus, MessageRecord } from "./api/types";
import { Composer } from "./components/Composer";
import { ConversationSidebar } from "./components/ConversationSidebar";
import { MessageList } from "./components/MessageList";
import { SourcesDrawer } from "./components/SourcesDrawer";
import { WelcomeScreen } from "./components/WelcomeScreen";
import { isStreaming, sendChat, stopStreaming } from "./hooks/chatStream";
import { useAutoScroll } from "./hooks/useAutoScroll";
import { useChatStore } from "./state/chatStore";
import { vi } from "./i18n/vi";
import { extractCitationNumbers } from "./utils/citations";

const EMPTY_CONFIG: AppConfig = {
  profile: "unknown",
  model: "Mô hình cục bộ",
  gguf_file: null,
  corpus_label: "small",
  snapshot_year: 2021,
  suggestions: [],
};
const EMPTY_MESSAGES: MessageRecord[] = [];

function storedMessage(record: MessageRecord): MessageRecord {
  const role = record.role === "user" ? "user" : "assistant";
  const sources = record.sources ?? [];
  const trace = record.trace ?? undefined;
  const notices =
    record.notices?.length
      ? record.notices
      : (trace?.notices ?? []).map((notice) => notice.message);
  return {
    id: record.id,
    role,
    content: record.content,
    route: typeof record.route === "string" ? record.route : null,
    sources,
    citations: record.citations ?? extractCitationNumbers(record.content, sources),
    rejected: record.rejected ?? false,
    rejection_reason: record.rejection_reason,
    truncated: record.truncated ?? false,
    trace,
    notices,
    statuses: record.statuses ?? [],
  };
}

export function App() {
  const conversations = useChatStore((state) => state.conversations);
  const activeId = useChatStore((state) => state.activeId);
  const messages = useChatStore((state) =>
    state.activeId ? state.messages[state.activeId] ?? EMPTY_MESSAGES : EMPTY_MESSAGES,
  );
  const setConversations = useChatStore((state) => state.setConversations);
  const upsertConversation = useChatStore((state) => state.upsertConversation);
  const removeConversation = useChatStore((state) => state.removeConversation);
  const setActiveId = useChatStore((state) => state.setActiveId);
  const setMessages = useChatStore((state) => state.setMessages);
  const [config, setConfig] = useState<AppConfig>(EMPTY_CONFIG);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthChecked, setHealthChecked] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [requestError, setRequestError] = useState<string | null>(null);
  const [drawer, setDrawer] = useState<{ sources: ArticleSource[]; citations: Citation[]; selected: number } | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [desktopSidebarCollapsed, setDesktopSidebarCollapsed] = useState(false);
  const [newConversationPending, setNewConversationPending] = useState(false);

  useEffect(() => {
    let active = true;
    const loadInitial = async () => {
      try {
        const [appConfig, items] = await Promise.all([getConfig(), listConversations()]);
        if (active) {
          setConfig(appConfig);
          setConversations(items);
          setLoadError(null);
        }
      } catch (error) {
        if (active) setLoadError(error instanceof Error ? error.message : String(error));
      }
      try {
        const currentHealth = await getHealth();
        if (active) {
          setHealth(currentHealth);
          setHealthChecked(true);
        }
      } catch {
        if (active) {
          setHealth(null);
          setHealthChecked(true);
        }
      }
    };
    void loadInitial();
    const timer = window.setInterval(() => {
      void getHealth()
        .then((currentHealth) => {
          setHealth(currentHealth);
          setHealthChecked(true);
        })
        .catch(() => {
          setHealth(null);
          setHealthChecked(true);
        });
    }, 30_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [setConversations]);

  const activeConversation = useMemo(
    () => conversations.find((conversation) => conversation.id === activeId),
    [activeId, conversations],
  );

  const selectConversation = async (id: string) => {
    setActiveId(id);
    setSidebarOpen(false);
    const messagesAtRequest = new Map(
      (useChatStore.getState().messages[id] ?? []).map((message) => [message.id, message]),
    );
    try {
      const conversation = await getConversation(id);
      const mergedMessages = new Map(
        (conversation.messages ?? []).map(storedMessage).map((message) => [message.id, message]),
      );
      for (const message of useChatStore.getState().messages[id] ?? []) {
        if (message.streaming || messagesAtRequest.get(message.id) !== message) {
          mergedMessages.set(message.id, message);
        }
      }
      setMessages(id, [...mergedMessages.values()]);
    } catch (error) {
      setRequestError(error instanceof Error ? error.message : String(error));
    }
  };

  const startConversation = () => {
    setRequestError(null);
    setActiveId(null);
    setSidebarOpen(false);
  };

  const deleteSelectedConversation = async (conversation: ConversationSummary) => {
    if (!window.confirm(`Xóa cuộc trò chuyện “${conversation.title}”?`)) return;
    try {
      await deleteConversation(conversation.id);
      removeConversation(conversation.id);
    } catch (error) {
      setRequestError(error instanceof Error ? error.message : String(error));
    }
  };

  const renameSelectedConversation = async (conversation: ConversationSummary, title: string) => {
    try {
      const updated = await renameConversation(conversation.id, title);
      upsertConversation(updated);
    } catch (error) {
      setRequestError(error instanceof Error ? error.message : String(error));
    }
  };

  const submitQuestion = (question: string, mode: ChatMode = "auto") => {
    setRequestError(null);
    if (isStreaming(activeId)) return false;
    const creatingFromPrompt = activeId === null;
    if (creatingFromPrompt) setNewConversationPending(true);
    void sendChat(activeId, question, mode, (error) => setRequestError(error.message)).finally(() => {
      if (creatingFromPrompt) setNewConversationPending(false);
    });
    return true;
  };

  const onCitation = (sources: ArticleSource[], selected: number, citations: Citation[]) => {
    setDrawer({ sources, selected, citations });
  };
  const busy = isStreaming(activeId) || (activeId === null && newConversationPending);
  const {
    viewportRef,
    showScrollButton,
    onScroll: handleChatScroll,
    scrollToBottom,
  } = useAutoScroll(messages, busy);
  const modelState = health?.llm ?? "unknown";
  const indexState = health?.index ?? "unknown";

  return (
    <div
      className={`app-shell${drawer ? " app-shell--drawer" : ""}${desktopSidebarCollapsed ? " app-shell--sidebar-collapsed" : ""}`}
    >
      <ConversationSidebar
        conversations={conversations}
        activeId={activeId}
        open={sidebarOpen}
        error={loadError}
        profile={config.profile}
        status={health?.status ?? "unknown"}
        onClose={() => setSidebarOpen(false)}
        onNew={() => void startConversation()}
        onSelect={(id) => void selectConversation(id)}
        onRename={(conversation, title) => void renameSelectedConversation(conversation, title)}
        onDelete={(conversation) => void deleteSelectedConversation(conversation)}
      />
      {sidebarOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Đóng danh sách hội thoại"
          onClick={() => setSidebarOpen(false)}
        />
      )}
      <main className="main-panel">
        <header className="topbar">
          <div className="topbar-state">
            <button
              className="icon-button desktop-sidebar-toggle"
              type="button"
              aria-label={
                desktopSidebarCollapsed
                  ? "Mở danh sách hội thoại trên máy tính"
                  : "Thu gọn danh sách hội thoại"
              }
              aria-controls="conversation-sidebar"
              aria-expanded={!desktopSidebarCollapsed}
              onClick={() => setDesktopSidebarCollapsed((collapsed) => !collapsed)}
            >
              {desktopSidebarCollapsed ? (
                <PanelLeftOpen size={20} aria-hidden="true" />
              ) : (
                <PanelLeftClose size={20} aria-hidden="true" />
              )}
            </button>
            <button
              className="icon-button mobile-menu"
              type="button"
              aria-label={sidebarOpen ? "Đóng danh sách hội thoại" : "Mở danh sách hội thoại"}
              aria-controls="conversation-sidebar"
              aria-expanded={sidebarOpen}
              onClick={() => setSidebarOpen((current) => !current)}
            >
              <Menu size={20} aria-hidden="true" />
            </button>
            <p className="topbar-title">{activeConversation?.title || vi.app.title}</p>
          </div>
          <div className="topbar-state">
            <span>{vi.app.snapshot} {config.snapshot_year}</span>
          </div>
        </header>
        {modelState === "down" && (
          <div className="health-banner" role="status">
            {vi.banner.llmDown}
          </div>
        )}
        {indexState !== "loaded" && indexState !== "unknown" && (
          <div className="health-banner" role="alert">
            Chỉ mục tra cứu chưa sẵn sàng: {indexState}. {vi.banner.noIndex}
          </div>
        )}
        {healthChecked && health === null && (
          <div className="health-banner" role="alert">
            Không kết nối được máy chủ. Kiểm tra API đang chạy rồi tải lại trang.
          </div>
        )}
        <section
          ref={viewportRef}
          className="chat-scroll"
          aria-label="Nội dung hội thoại"
          onScroll={handleChatScroll}
        >
          {requestError && <p className="error-card" role="alert">{requestError}</p>}
          {messages.length === 0 ? (
            <WelcomeScreen
              suggestions={config.suggestions}
              disabled={busy}
              onSuggestion={(question) => submitQuestion(question)}
            />
          ) : (
            <MessageList messages={messages} onCitation={onCitation} />
          )}
          {showScrollButton && (
            <button type="button" className="scroll-bottom" onClick={scrollToBottom}>
              Xuống cuối
            </button>
          )}
        </section>
        <div className="composer-wrap">
          <Composer
            busy={busy}
            onSend={submitQuestion}
            onStop={() => stopStreaming(activeId)}
          />
        </div>
        <footer className="disclaimer">
          {vi.disclaimer.replace("{year}", String(config.snapshot_year))}
        </footer>
      </main>
      <SourcesDrawer
        sources={drawer?.sources ?? []}
        selected={drawer?.selected ?? null}
        citations={drawer?.citations ?? []}
        onClose={() => setDrawer(null)}
      />
    </div>
  );
}
