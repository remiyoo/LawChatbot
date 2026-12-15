export interface SSEEvent {
  event: string;
  data: string;
}

export async function* parseSSE(
  stream: ReadableStream<Uint8Array>,
  signal?: AbortSignal,
): AsyncGenerator<SSEEvent> {
  const reader = stream.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";
  let eventName = "message";
  let dataLines: string[] = [];

  const dispatch = (): SSEEvent | null => {
    if (dataLines.length === 0) {
      eventName = "message";
      return null;
    }
    const result = { event: eventName, data: dataLines.join("\n") };
    eventName = "message";
    dataLines = [];
    return result;
  };

  const consumeLine = (line: string): SSEEvent | null => {
    const normalized = line.endsWith("\r") ? line.slice(0, -1) : line;
    if (normalized === "") return dispatch();
    if (normalized.startsWith(":")) return null;
    const separator = normalized.indexOf(":");
    const field = separator < 0 ? normalized : normalized.slice(0, separator);
    let value = separator < 0 ? "" : normalized.slice(separator + 1);
    if (value.startsWith(" ")) value = value.slice(1);
    if (field === "event") eventName = value || "message";
    if (field === "data") dataLines.push(value);
    return null;
  };

  const onAbort = (): void => {
    void reader.cancel();
  };
  signal?.addEventListener("abort", onAbort, { once: true });

  try {
    while (true) {
      if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
      const { value, done } = await reader.read();
      if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let newline = buffer.indexOf("\n");
      while (newline >= 0) {
        const event = consumeLine(buffer.slice(0, newline));
        buffer = buffer.slice(newline + 1);
        if (event) yield event;
        newline = buffer.indexOf("\n");
      }
    }

    buffer += decoder.decode();
    if (buffer.length > 0) {
      const event = consumeLine(buffer);
      if (event) yield event;
    }
    const trailing = dispatch();
    if (trailing) yield trailing;
  } catch (error) {
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
    throw error;
  } finally {
    signal?.removeEventListener("abort", onAbort);
    reader.releaseLock();
  }
}

export function parseEventData<T>(event: SSEEvent): T {
  return JSON.parse(event.data) as T;
}
