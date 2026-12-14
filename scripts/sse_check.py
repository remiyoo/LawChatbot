"""Report arrival times and SSE event names through the local web proxy."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:3000/api/chat")
    parser.add_argument("--message", default="Quy định này được áp dụng như thế nào?")
    args = parser.parse_args()
    payload = json.dumps(
        {"conversation_id": None, "message": args.message, "mode": "search"},
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        args.url,
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            if response.headers.get_content_type() != "text/event-stream":
                raise ValueError(
                    f"Expected SSE response; received {response.headers.get_content_type()}."
                )
            for raw_line in response:
                line = raw_line.decode("utf-8", errors="strict").strip()
                if line.startswith("event:"):
                    print(f"{time.perf_counter() - started:.3f}s {line[6:].strip()}")
    except urllib.error.URLError as exc:
        raise SystemExit(f"Could not reach the local web/API stack at {args.url}: {exc}") from exc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
