import { useCallback, useEffect, useRef, useState } from "react";

export function useAutoScroll<T>(items: T[], streaming: boolean) {
  const viewportRef = useRef<HTMLElement>(null);
  const isAtBottom = useRef(true);
  const [showScrollButton, setShowScrollButton] = useState(false);

  const onScroll = useCallback(() => {
    const viewport = viewportRef.current;
    if (!viewport) return;
    isAtBottom.current = viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < 96;
    setShowScrollButton(streaming && !isAtBottom.current);
  }, [streaming]);

  const scrollToBottom = useCallback(() => {
    const viewport = viewportRef.current;
    if (!viewport) return;
    viewport.scrollTop = viewport.scrollHeight;
    isAtBottom.current = true;
    setShowScrollButton(false);
  }, []);

  useEffect(() => {
    if (!isAtBottom.current) {
      setShowScrollButton(streaming);
      return;
    }
    const viewport = viewportRef.current;
    if (viewport) viewport.scrollTop = viewport.scrollHeight;
  }, [items, streaming]);

  return { viewportRef, showScrollButton, onScroll, scrollToBottom };
}
