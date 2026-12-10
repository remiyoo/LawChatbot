import json, time, urllib.request

body = json.dumps({
    "messages": [{"role": "user", "content": "Xin chào, bạn là ai? Trả lời ngắn gọn bằng tiếng Việt."}],
    "max_tokens": 80,
}).encode("utf-8")

req = urllib.request.Request(
    "http://localhost:8080/v1/chat/completions",
    data=body,
    headers={"Content-Type": "application/json"},
)

t = time.time()
r = json.load(urllib.request.urlopen(req, timeout=300))
print(r["choices"][0]["message"]["content"])
print(f"{time.time() - t:.1f} giây")
print(r.get("timings"))