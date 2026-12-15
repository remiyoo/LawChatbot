import { ArrowUp, Square } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { ChatMode } from "../api/types";
import { vi } from "../i18n/vi";

interface ComposerProps {
  busy: boolean;
  onSend: (message: string, mode: ChatMode) => boolean | void;
  onStop: () => void;
}

export function Composer({ busy, onSend, onStop }: ComposerProps) {
  const [value, setValue] = useState("");
  const [mode, setMode] = useState<ChatMode>("auto");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = `${Math.min(textarea.scrollHeight, 180)}px`;
    textarea.style.overflowY = textarea.scrollHeight > 180 ? "auto" : "hidden";
  }, [value]);

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const message = value.trim();
    if (!message || busy) return;
    if (onSend(message, mode) !== false) setValue("");
  };
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  };

  return (
    <form className="composer" onSubmit={submit} aria-label={vi.composer.label}>
      <label className="sr-only" htmlFor="question-input">Câu hỏi của bạn</label>
      <textarea
        ref={textareaRef}
        id="question-input"
        value={value}
        onChange={(event) => setValue(event.target.value)}
        onKeyDown={onKeyDown}
        placeholder={vi.composer.placeholder}
        maxLength={2000}
        rows={1}
        disabled={busy}
      />
      <div className="composer-actions">
        <label className="sr-only" htmlFor="chat-mode">Chế độ trả lời</label>
        <select
          id="chat-mode"
          className="mode-select"
          aria-label="Chế độ trả lời"
          value={mode}
          onChange={(event) => {
            const selectedMode = event.target.value;
            if (selectedMode === "auto" || selectedMode === "search") setMode(selectedMode);
          }}
        >
          <option value="auto">{vi.composer.modeQa}</option>
          <option value="search">{vi.composer.modeSearch}</option>
        </select>
        {busy ? (
          <button type="button" className="stop-button" onClick={onStop} aria-label={vi.composer.stop}>
            <Square size={17} aria-hidden="true" />
          </button>
        ) : (
          <button type="submit" className="send-button" disabled={!value.trim()} aria-label={vi.composer.send}>
            <ArrowUp size={19} aria-hidden="true" />
          </button>
        )}
      </div>
    </form>
  );
}
