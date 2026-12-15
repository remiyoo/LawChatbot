import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Composer } from "./Composer";
import { describe, expect, it, vi } from "vitest";

describe("Composer", () => {
  it("submits on Enter and retains Shift+Enter as a newline", async () => {
    const user = userEvent.setup();
    const onSend = vi.fn();
    render(<Composer busy={false} onSend={onSend} onStop={vi.fn()} />);
    const input = screen.getByRole("textbox", { name: "Câu hỏi của bạn" });

    await user.type(input, "Quy định nào?");
    await user.keyboard("{Shift>}{Enter}{/Shift}");
    expect(input).toHaveValue("Quy định nào?\n");
    fireEvent.keyDown(input, { key: "Enter", code: "Enter", charCode: 13 });
    expect(onSend).toHaveBeenCalledWith("Quy định nào?", "auto");
    expect(input).toHaveValue("");
  });

  it("offers a stop control while the answer is streaming", async () => {
    const onStop = vi.fn();
    render(<Composer busy onSend={vi.fn()} onStop={onStop} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Dừng tạo câu trả lời" }));
    expect(onStop).toHaveBeenCalledOnce();
    expect(screen.getByPlaceholderText("Nhập câu hỏi về văn bản pháp luật")).toBeDisabled();
  });

  it("keeps typed text when changing modes and submits the selected API mode", async () => {
    const user = userEvent.setup();
    const onSend = vi.fn();
    render(<Composer busy={false} onSend={onSend} onStop={vi.fn()} />);
    const input = screen.getByRole("textbox", { name: "Câu hỏi của bạn" });
    await user.type(input, "Tra cứu điều kiện");
    await user.selectOptions(screen.getByRole("combobox", { name: "Chế độ trả lời" }), "search");

    expect(input).toHaveValue("Tra cứu điều kiện");
    await user.click(input);
    await user.keyboard("{Enter}");
    expect(onSend).toHaveBeenCalledWith("Tra cứu điều kiện", "search");
  });

  it("auto-grows the textarea up to its configured maximum", async () => {
    const user = userEvent.setup();
    render(<Composer busy={false} onSend={vi.fn()} onStop={vi.fn()} />);
    const input = screen.getByRole("textbox", { name: "Câu hỏi của bạn" });
    Object.defineProperty(input, "scrollHeight", { configurable: true, value: 96 });
    await user.type(input, "Câu hỏi dài");
    expect(input).toHaveStyle({ height: "96px", overflowY: "hidden" });
  });
});
