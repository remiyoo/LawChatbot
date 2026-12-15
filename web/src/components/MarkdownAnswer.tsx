import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { ArticleSource } from "../api/types";
import { citationSource, linkifyCitations } from "../utils/citations";

interface MarkdownAnswerProps {
  content: string;
  sources: ArticleSource[];
  onCitation: (source: ArticleSource) => void;
}

export function MarkdownAnswer({ content, sources, onCitation }: MarkdownAnswerProps) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        a: ({ href, children }) => {
          const source = citationSource(href, sources);
          if (href?.startsWith("#citation-")) {
            if (!source) return <span className="citation-link">{children}</span>;
            return (
              <button
                type="button"
                className="citation-link"
                onClick={() => onCitation(source)}
                aria-label={`Mở nguồn Điều ${source.article_id}`}
              >
                Điều {source.article_id}
              </button>
            );
          }
          if (!href || !/^https?:\/\//i.test(href)) return <span>{children}</span>;
          return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>;
        },
      }}
    >
      {linkifyCitations(content, sources)}
    </ReactMarkdown>
  );
}
