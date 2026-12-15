import { MoreHorizontal, Pencil, Scale, SquarePen, Trash2, X } from "lucide-react";
import { createPortal } from "react-dom";
import type { ConversationSummary } from "../api/types";
import { vi } from "../i18n/vi";
import { useEffect, useRef, useState } from "react";

type DateGroup = { label: string; conversations: ConversationSummary[] };

export function groupConversationsByDate(
  conversations: ConversationSummary[],
  now = new Date(),
): DateGroup[] {
  const startToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startYesterday = startToday - 24 * 60 * 60 * 1000;
  const startWeek = startToday - 7 * 24 * 60 * 60 * 1000;
  const groups = new Map<string, ConversationSummary[]>([
    ["Hôm nay", []],
    ["Hôm qua", []],
    ["7 ngày qua", []],
    ["Cũ hơn", []],
  ]);
  for (const conversation of conversations) {
    const updatedAt = Date.parse(conversation.updated_at);
    const label =
      Number.isFinite(updatedAt) && updatedAt >= startToday
        ? "Hôm nay"
        : Number.isFinite(updatedAt) && updatedAt >= startYesterday
          ? "Hôm qua"
        : Number.isFinite(updatedAt) && updatedAt >= startWeek
          ? "7 ngày qua"
          : "Cũ hơn";
    groups.get(label)?.push(conversation);
  }
  return [...groups].map(([label, items]) => ({ label, conversations: items })).filter((group) => group.conversations.length > 0);
}

interface ConversationSidebarProps {
  conversations: ConversationSummary[];
  activeId: string | null;
  open: boolean;
  error: string | null;
  profile: string;
  status: string;
  onClose: () => void;
  onNew: () => void;
  onSelect: (id: string) => void;
  onRename: (conversation: ConversationSummary, title: string) => void;
  onDelete: (conversation: ConversationSummary) => void;
}

export function ConversationSidebar({
  conversations,
  activeId,
  open,
  error,
  profile,
  status,
  onClose,
  onNew,
  onSelect,
  onRename,
  onDelete,
}: ConversationSidebarProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState("");
  const [openMenuId, setOpenMenuId] = useState<string | null>(null);
  const groups = groupConversationsByDate(
    conversations.filter((conversation) => conversation.message_count !== 0),
  );

  const saveRename = (conversation: ConversationSummary) => {
    const title = draftTitle.trim();
    if (!title) return;
    onRename(conversation, title);
    setEditingId(null);
    setDraftTitle("");
  };

  return (
    <aside id="conversation-sidebar" className="sidebar" data-open={open} aria-label="Danh sách hội thoại">
      <div className="sidebar-header">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true"><Scale size={18} /></span>
          <span>{vi.app.title}</span>
        </div>
        <button className="icon-button sidebar-close" type="button" aria-label="Đóng danh sách hội thoại" onClick={onClose}>
          <X size={19} aria-hidden="true" />
        </button>
      </div>
      <button type="button" className="sidebar-new" onClick={onNew}>
        <SquarePen size={17} aria-hidden="true" />
        {vi.sidebar.new}
      </button>
      <p className="sidebar-label">{vi.sidebar.title}</p>
      <nav className="conversation-groups" aria-label="Các cuộc trò chuyện">
        {error && <p className="sidebar-error" role="alert">{error}</p>}
        {groups.length === 0 && !error && <p className="sidebar-empty">{vi.sidebar.empty}</p>}
        {groups.map((group) => (
          <section className="conversation-group" key={group.label}>
            <h2 className="sidebar-label">{group.label}</h2>
            {group.conversations.map((conversation) => (
              <div className="conversation-item" key={conversation.id} aria-current={activeId === conversation.id ? "page" : undefined}>
                {editingId === conversation.id ? (
                  <input
                    autoFocus
                    className="conversation-title-input"
                    aria-label={`Tên hội thoại ${conversation.title}`}
                    value={draftTitle}
                    onChange={(event) => setDraftTitle(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") {
                        event.preventDefault();
                        saveRename(conversation);
                      } else if (event.key === "Escape") {
                        setEditingId(null);
                        setDraftTitle("");
                      }
                    }}
                  />
                ) : (
                  <button className="conversation-title" type="button" onClick={() => onSelect(conversation.id)} title={conversation.title}>
                    {conversation.title || "Cuộc trò chuyện mới"}
                  </button>
                )}
                {editingId !== conversation.id && (
                  <ConversationActionsMenu
                    conversation={conversation}
                    open={openMenuId === conversation.id}
                    onToggle={() => setOpenMenuId((current) => current === conversation.id ? null : conversation.id)}
                    onClose={() => setOpenMenuId(null)}
                    onRename={() => {
                      setOpenMenuId(null);
                      setEditingId(conversation.id);
                      setDraftTitle(conversation.title);
                    }}
                    onDelete={() => {
                      setOpenMenuId(null);
                      onDelete(conversation);
                    }}
                  />
                )}
              </div>
            ))}
          </section>
        ))}
      </nav>
      <div className="sidebar-footer">
        <span className={`status-dot status-${status}`} aria-hidden="true" />
        {profile.toUpperCase()} · {status}
      </div>
    </aside>
  );
}

function ConversationActionsMenu({
  conversation,
  open,
  onToggle,
  onClose,
  onRename,
  onDelete,
}: {
  conversation: ConversationSummary;
  open: boolean;
  onToggle: () => void;
  onClose: () => void;
  onRename: () => void;
  onDelete: () => void;
}) {
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState({ top: 0, left: 0 });

  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target;
      if (
        target instanceof Node &&
        !triggerRef.current?.contains(target) &&
        !menuRef.current?.contains(target)
      ) {
        onClose();
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    window.addEventListener("resize", onClose);
    window.addEventListener("scroll", onClose, true);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("resize", onClose);
      window.removeEventListener("scroll", onClose, true);
    };
  }, [open, onClose]);

  useEffect(() => {
    if (open) menuRef.current?.querySelector<HTMLButtonElement>('[role="menuitem"]')?.focus();
  }, [open]);

  const toggleMenu = () => {
    if (!open) {
      const rect = triggerRef.current?.getBoundingClientRect();
      if (rect) {
        const width = 176;
        const height = 96;
        setPosition({
          top: rect.bottom + height + 8 <= window.innerHeight
            ? rect.bottom + 4
            : Math.max(8, rect.top - height - 4),
          left: Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8)),
        });
      }
    }
    onToggle();
  };

  return (
    <>
      <button
        ref={triggerRef}
        className="icon-button conversation-actions-trigger"
        type="button"
        aria-label={`Tùy chọn ${conversation.title}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={toggleMenu}
      >
        <MoreHorizontal size={18} aria-hidden="true" />
      </button>
      {open && createPortal(
        <div
          ref={menuRef}
          className="conversation-menu"
          role="menu"
          aria-label={`Tùy chọn ${conversation.title}`}
          style={{ top: position.top, left: position.left }}
        >
          <button type="button" role="menuitem" onClick={onRename}>
            <Pencil size={15} aria-hidden="true" />
            Đổi tên
          </button>
          <button type="button" role="menuitem" onClick={onDelete}>
            <Trash2 size={15} aria-hidden="true" />
            Xóa
          </button>
        </div>,
        document.body,
      )}
    </>
  );
}
