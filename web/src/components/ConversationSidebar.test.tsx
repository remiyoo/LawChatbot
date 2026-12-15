import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ConversationSummary } from "../api/types";
import { describe, expect, it, vi } from "vitest";
import { ConversationSidebar, groupConversationsByDate } from "./ConversationSidebar";

const reference = new Date(2025, 2, 10, 12);
const conversation = (id: string, updated_at: string): ConversationSummary => ({
  id,
  title: id,
  mode: "qa",
  created_at: updated_at,
  updated_at,
});

describe("groupConversationsByDate", () => {
  it("groups conversations into today, the previous six days, and older", () => {
    const groups = groupConversationsByDate(
      [
        conversation("today", new Date(2025, 2, 10, 2).toISOString()),
        conversation("yesterday", new Date(2025, 2, 9, 12).toISOString()),
        conversation("recent", new Date(2025, 2, 5, 12).toISOString()),
        conversation("old", new Date(2025, 2, 2, 12).toISOString()),
      ],
      reference,
    );
    expect(groups.map((group) => [group.label, group.conversations.map((item) => item.id)])).toEqual([
      ["Hôm nay", ["today"]],
      ["Hôm qua", ["yesterday"]],
      ["7 ngày qua", ["recent"]],
      ["Cũ hơn", ["old"]],
    ]);
  });

  it("omits search and supports inline rename with Enter or Escape", () => {
    const item = conversation("conversation", new Date().toISOString());
    const onRename = vi.fn();
    render(
      <ConversationSidebar
        conversations={[item]}
        activeId={item.id}
        open
        error={null}
        profile="cpu"
        status="degraded"
        onClose={vi.fn()}
        onNew={vi.fn()}
        onSelect={vi.fn()}
        onRename={onRename}
        onDelete={vi.fn()}
      />,
    );

    expect(screen.queryByRole("searchbox")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: `Tùy chọn ${item.title}` }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Đổi tên" }));
    const input = screen.getByRole("textbox", { name: `Tên hội thoại ${item.title}` });
    fireEvent.change(input, { target: { value: "Tên mới" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onRename).toHaveBeenCalledWith(item, "Tên mới");

    fireEvent.click(screen.getByRole("button", { name: `Tùy chọn ${item.title}` }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Đổi tên" }));
    const cancelledInput = screen.getByRole("textbox", {
      name: `Tên hội thoại ${item.title}`,
    });
    fireEvent.change(cancelledInput, { target: { value: "Không lưu" } });
    fireEvent.keyDown(cancelledInput, { key: "Escape" });
    expect(onRename).toHaveBeenCalledOnce();
    expect(screen.queryByRole("textbox", { name: `Tên hội thoại ${item.title}` })).toBeNull();
  });

  it("opens a keyboard-accessible action menu and renames without selecting the conversation", async () => {
    const user = userEvent.setup();
    const item = conversation("conversation", new Date().toISOString());
    const onRename = vi.fn();
    const onSelect = vi.fn();
    render(
      <ConversationSidebar
        conversations={[item]}
        activeId={item.id}
        open
        error={null}
        profile="cpu"
        status="degraded"
        onClose={vi.fn()}
        onNew={vi.fn()}
        onSelect={onSelect}
        onRename={onRename}
        onDelete={vi.fn()}
      />,
    );

    await user.click(screen.getByRole("button", { name: `Tùy chọn ${item.title}` }));
    const renameItem = screen.getByRole("menuitem", { name: "Đổi tên" });
    expect(renameItem).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: `Tùy chọn ${item.title}` }));
    await user.click(screen.getByRole("menuitem", { name: "Đổi tên" }));
    expect(screen.getByRole("textbox", { name: `Tên hội thoại ${item.title}` })).toBeInTheDocument();
    expect(onSelect).not.toHaveBeenCalled();
  });

  it("closes the action menu on outside click and routes delete without selecting", async () => {
    const user = userEvent.setup();
    const item = conversation("conversation", new Date().toISOString());
    const onDelete = vi.fn();
    const onSelect = vi.fn();
    render(
      <ConversationSidebar
        conversations={[item]}
        activeId={null}
        open
        error={null}
        profile="cpu"
        status="degraded"
        onClose={vi.fn()}
        onNew={vi.fn()}
        onSelect={onSelect}
        onRename={vi.fn()}
        onDelete={onDelete}
      />,
    );

    await user.click(screen.getByRole("button", { name: `Tùy chọn ${item.title}` }));
    await user.click(document.body);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: `Tùy chọn ${item.title}` }));
    await user.click(screen.getByRole("menuitem", { name: "Xóa" }));
    expect(onDelete).toHaveBeenCalledWith(item);
    expect(onSelect).not.toHaveBeenCalled();
  });
});
