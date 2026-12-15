import type { ArticleSource } from "../api/types";

const CODE_SPANS = /(```[\s\S]*?```|~~~[\s\S]*?~~~|`+[^`\n]*`+)/g;
const CITATION = /\[(\d+)\]/g;

function validCitation(number: string, sources: ArticleSource[]): boolean {
  return sources.some((source) => source.n === Number(number));
}

export function linkifyCitations(markdown: string, sources: ArticleSource[]): string {
  return markdown
    .split(CODE_SPANS)
    .map((part, index) => {
      if (index % 2 === 1) return part;
      return part.replace(CITATION, (_match, number: string) =>
        validCitation(number, sources)
          ? `[${number}](#citation-${number})`
          : "",
      );
    })
    .join("");
}

export function extractCitationNumbers(markdown: string, sources: ArticleSource[]): number[] {
  const numbers = new Set<number>();
  for (const [index, part] of markdown.split(CODE_SPANS).entries()) {
    if (index % 2 === 1) continue;
    for (const match of part.matchAll(CITATION)) {
      if (validCitation(match[1], sources)) numbers.add(Number(match[1]));
    }
  }
  return [...numbers];
}

export function citationSource(
  href: string | undefined,
  sources: ArticleSource[],
): ArticleSource | null {
  if (!href?.startsWith("#citation-")) return null;
  const number = Number(href.slice("#citation-".length));
  if (!Number.isInteger(number) || number < 1) return null;
  return sources.find((source) => source.n === number) ?? null;
}
