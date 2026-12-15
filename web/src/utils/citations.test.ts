import { citationSource, extractCitationNumbers, linkifyCitations } from "./citations";
import type { ArticleSource } from "../api/types";
import { describe, expect, it } from "vitest";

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

describe("citation helpers", () => {
  it("turns answer citations into local source links", () => {
    expect(linkifyCitations("Căn cứ [1].", [source])).toBe("Căn cứ [1](#citation-1).");
    expect(citationSource("#citation-1", [source])).toBe(source);
  });

  it("does not rewrite citations inside inline or fenced code", () => {
    expect(linkifyCitations("`[1]` and [1]\n```txt\n[1]\n```", [source])).toBe(
      "`[1]` and [1](#citation-1)\n```txt\n[1]\n```",
    );
    expect(extractCitationNumbers("`[1]` and [1]\n```txt\n[1]\n```", [source])).toEqual([1]);
  });

  it("rejects malformed, missing, and non-citation links", () => {
    expect(linkifyCitations("Outside [2] [0].", [source])).toBe("Outside  .");
    expect(citationSource("#citation-0", [source])).toBeNull();
    expect(citationSource("#citation-abc", [source])).toBeNull();
    expect(citationSource("https://example.test", [source])).toBeNull();
    expect(citationSource("#citation-2", [source])).toBeNull();
  });
});
