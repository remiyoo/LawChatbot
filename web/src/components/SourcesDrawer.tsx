import { X } from "lucide-react";
import type { ArticleSource, Citation } from "../api/types";
import { useState } from "react";
import { vi } from "../i18n/vi";

interface SourcesDrawerProps {
  sources: ArticleSource[];
  selected: number | null;
  citations?: Citation[];
  onClose: () => void;
}

export function SourcesDrawer({ sources, selected, citations = [], onClose }: SourcesDrawerProps) {
  if (selected === null) return null;
  return (
    <>
      <button className="drawer-backdrop" type="button" aria-label="Đóng nguồn" onClick={onClose} />
      <aside className="sources-drawer" aria-label="Nguồn trích dẫn">
        <div className="drawer-header">
          <h2>{vi.sources.title} ({sources.length})</h2>
          <button className="icon-button" type="button" aria-label="Đóng" onClick={onClose}>
            <X size={20} aria-hidden="true" />
          </button>
        </div>
        <SourceList sources={sources} highlight={selected} citations={citations} />
      </aside>
    </>
  );
}

export function SourceList({
  sources,
  highlight,
  citations = [],
}: {
  sources: ArticleSource[];
  highlight?: number | null;
  citations?: Citation[];
}) {
  if (sources.length === 0) return <p className="sidebar-empty">Chưa có điều luật được truy hồi.</p>;
  return (
    <div className="source-list">
      {sources.map((source) => (
        <SourceCard
          key={`${source.n}-${source.law_id}-${source.article_id}`}
          source={source}
          highlight={highlight === source.n}
          cited={citations.includes(source.n)}
        />
      ))}
    </div>
  );
}

function SourceCard({
  source,
  highlight,
  cited,
}: {
  source: ArticleSource;
  highlight: boolean;
  cited: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <article className="source-card" data-highlighted={highlight}>
      <p className="source-card-title">
        Điều {source.article_id} · {source.law_id.toUpperCase()} · {source.law_year ?? "Không rõ năm"}
        {highlight && <span className="sr-only"> (đang được chọn)</span>}
      </p>
      <div className="source-meta">{source.title} · Điểm {source.score.toFixed(4)} · Thứ hạng {source.rank}</div>
      <p className={`source-text${expanded ? " source-text-expanded" : ""}`}>{source.text}</p>
      {source.text.length > 240 && (
        <button className="secondary-button source-more" type="button" onClick={() => setExpanded((value) => !value)}>
          {expanded ? "Thu gọn" : "Xem thêm"}
        </button>
      )}
      {cited && <span className="source-cited">{vi.sources.cited}</span>}
    </article>
  );
}
