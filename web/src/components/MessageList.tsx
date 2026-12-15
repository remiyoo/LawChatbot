import { BookOpen, Bot, UserRound } from "lucide-react";
import type { ArticleSource, Citation, MessageRecord } from "../api/types";
import { MarkdownAnswer } from "./MarkdownAnswer";
import { SourceList } from "./SourcesDrawer";
import { vi } from "../i18n/vi";

function formatMilliseconds(value: number): string {
  return `${value.toLocaleString("vi-VN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ms`;
}

interface MessageListProps {
  messages: MessageRecord[];
  onCitation: (sources: ArticleSource[], n: number, citations: Citation[]) => void;
}

export function MessageList({ messages, onCitation }: MessageListProps) {
  return (
    <div className="message-list" aria-live="polite">
      {messages.map((message) => {
        const sources = message.sources ?? [];
        const visibleSources = message.rejected ? sources.slice(0, 3) : sources;
        const timings = Object.entries(message.trace?.timings ?? {}).filter(
          ([name, value]) => vi.process.timings[name as keyof typeof vi.process.timings] !== undefined && Number.isFinite(value),
        );
        const responseMode = message.trace?.response_mode;
        const statuses = (message.statuses ?? []).flatMap((status) => {
          const label = vi.process.steps[status.step as keyof typeof vi.process.steps];
          if (!label || !["start", "done"].includes(status.state)) return [];
          const progress = vi.process.progress[status.state as keyof typeof vi.process.progress];
          return [
            `${label}: ${progress}${
              status.elapsed_ms !== undefined && Number.isFinite(status.elapsed_ms)
                ? ` · ${formatMilliseconds(status.elapsed_ms)}`
                : ""
            }`,
          ];
        });
        const showProcessing =
          Boolean(message.streaming) ||
          Boolean(responseMode) ||
          timings.length > 0 ||
          statuses.length > 0;
        const failed = message.trace?.completion_state === "failed";
        return (
          <article
            className={`message ${message.role === "user" ? "message-user" : "message-assistant"}`}
            key={message.id}
          >
            <div className="message-role">
              {message.role === "user" ? <UserRound size={16} aria-hidden="true" /> : <Bot size={16} aria-hidden="true" />}
              {message.role === "user" ? "Bạn" : "Trợ lý pháp luật"}
            </div>
            <div className="message-content">
              {message.role === "assistant" ? (
                message.rejected ? (
                  <div className="rejection-card" role="status">{vi.reject.text}</div>
                ) : (
                  <MarkdownAnswer
                    content={message.content}
                    sources={sources}
                    onCitation={(source) => onCitation(sources, source.n, message.citations ?? [])}
                  />
                )
              ) : (
                <p>{message.content}</p>
              )}
            </div>
            {message.notices?.map((notice, index) => (
              <div className="notice-banner" role="status" key={`${message.id}-notice-${index}`}>{notice}</div>
            ))}
            {Boolean(message.truncated) && (
              <div className="truncated-card" role="status">Câu trả lời đã bị ngắt. Bạn có thể hỏi tiếp để tiếp tục.</div>
            )}
            {(message.error || failed) && (
              <div className="error-card" role="alert">
                {message.error ?? vi.process.failed}
              </div>
            )}
            {showProcessing && (
              <details className="process-panel" open={message.streaming}>
                <summary>{message.streaming ? vi.process.running : vi.process.title}</summary>
                <ul>
                  {Boolean(message.streaming) && statuses.map((status, index) => (
                    <li key={`${status}-${index}`}>{status}</li>
                  ))}
                  {!message.streaming && responseMode && (
                    <li>{vi.process.responseModes[responseMode]}</li>
                  )}
                  {!message.streaming && timings.map(([name, elapsed]) => (
                    <li key={name}>
                      {vi.process.timings[name as keyof typeof vi.process.timings]}: {formatMilliseconds(elapsed)}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {message.role === "assistant" && sources.length > 0 && (
              <details className="process-panel" open={message.rejected}>
                <summary><BookOpen size={14} aria-hidden="true" /> Nguồn tham khảo ({visibleSources.length})</summary>
                <SourceList sources={visibleSources} citations={message.citations} />
              </details>
            )}
          </article>
        );
      })}
    </div>
  );
}
