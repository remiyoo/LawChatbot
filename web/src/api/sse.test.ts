import { parseSSE } from "./sse";
import { describe, expect, it } from "vitest";

async function collect(chunks: Uint8Array[]): Promise<Array<{ event: string; data: string }>> {
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(chunk);
      controller.close();
    },
  });
  const events = [];
  for await (const event of parseSSE(stream)) events.push(event);
  return events;
}

describe("parseSSE", () => {
  it("parses several events and multiline data across arbitrary chunks", async () => {
    const encoder = new TextEncoder();
    const text = 'event: token\ndata: {"text":"a"}\n\nevent: final\ndata: first\ndata: second\n\n';
    const chunks = [text.slice(0, 9), text.slice(9, 37), text.slice(37)].map((chunk) => encoder.encode(chunk));
    await expect(collect(chunks)).resolves.toEqual([
      { event: "token", data: '{"text":"a"}' },
      { event: "final", data: "first\nsecond" },
    ]);
  });

  it("decodes a Vietnamese character split between UTF-8 chunks", async () => {
    const encoded = new TextEncoder().encode("data: Điều\n\n");
    const split = encoded.findIndex((byte, index) => byte >= 0xc0 && index + 1 < encoded.length);
    await expect(collect([encoded.slice(0, split + 1), encoded.slice(split + 1)])).resolves.toEqual([
      { event: "message", data: "Điều" },
    ]);
  });

  it("supports CRLF boundaries and ignores heartbeat comments", async () => {
    const encoder = new TextEncoder();
    await expect(collect([encoder.encode(": ping\r\nevent: notice\r\ndata: done\r\n\r\n")])).resolves.toEqual([
      { event: "notice", data: "done" },
    ]);
  });
});
