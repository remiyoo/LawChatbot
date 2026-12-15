import { render, screen } from "@testing-library/react";
import { MarkdownAnswer } from "./MarkdownAnswer";
import type { ArticleSource } from "../api/types";
import { describe, expect, it, vi } from "vitest";

const source: ArticleSource = {
  n: 1,
  law_id: "luat_a",
  article_id: "5",
  title: "Luật mẫu",
  text: "Nội dung điều luật.",
  score: 0.9,
  rank: 1,
  law_year: 2021,
};

describe("MarkdownAnswer", () => {
  it("renders a citation as a source button", async () => {
    const onCitation = vi.fn();
    render(<MarkdownAnswer content="Căn cứ [1]." sources={[source]} onCitation={onCitation} />);
    await screen.findByRole("button", { name: "Mở nguồn Điều 5" });
    screen.getByRole("button", { name: "Mở nguồn Điều 5" }).click();
    expect(onCitation).toHaveBeenCalledWith(source);
  });

  it("does not execute raw HTML scripts", () => {
    const { container } = render(
      <MarkdownAnswer
        content={'<script>window.__lawchatbot_test = "executed"</script>'}
        sources={[]}
        onCitation={vi.fn()}
      />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(window).not.toHaveProperty("__lawchatbot_test");
    expect(container.textContent).toContain("<script>");
  });
});
