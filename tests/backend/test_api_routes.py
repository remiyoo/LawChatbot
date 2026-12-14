import json

from fastapi.testclient import TestClient

import legalrag.api.main as api


class FakeRetriever:
    def search(self, query, *, top_k, chunk_candidates):
        hits, _ = self.search_with_timings(query, top_k=top_k, chunk_candidates=chunk_candidates)
        return hits

    def search_with_timings(self, query, *, top_k, chunk_candidates, progress_callback=None):
        if progress_callback is not None:
            progress_callback("retrieve", "start", None)
            progress_callback("retrieve", "done", 1.0)
            progress_callback("rerank", "start", None)
            progress_callback("rerank", "done", 2.0)
        return [
            {
                "law_id": "01/2021/nd-cp",
                "law_key": "01/2021/nd-cp",
                "article_id": "2",
                "law_year": 2021,
                "title": "Điều khoản",
                "text": "Nội dung điều khoản.",
                "score": 0.9,
            }
        ][:top_k], {"retrieve_ms": 1.0, "rerank_ms": 2.0}

    def close(self):
        pass


def _event_names(response_text: str) -> list[str]:
    return [
        line.removeprefix("event: ").strip()
        for line in response_text.splitlines()
        if line.startswith("event: ")
    ]


def test_conversation_endpoints_and_validation() -> None:
    with TestClient(api.app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert {"status", "llm", "index", "embed", "rerank"} <= health.json().keys()
        created = client.post("/api/conversations", json={})
        assert created.status_code == 201
        conversation_id = created.json()["id"]
        assert client.get(f"/api/conversations/{conversation_id}").json()["messages"] == []
        assert (
            client.patch(f"/api/conversations/{conversation_id}", json={"title": "Tên"}).json()[
                "title"
            ]
            == "Tên"
        )
        assert client.delete(f"/api/conversations/{conversation_id}").status_code == 204
        assert client.get(f"/api/conversations/{conversation_id}").status_code == 404
        assert client.post("/api/chat", json={"message": " "}).status_code == 422
        assert client.post("/api/chat", json={"message": "x" * 2001}).status_code == 422


def test_chat_streams_ordered_search_fallback_when_llm_is_down(monkeypatch) -> None:
    monkeypatch.setattr(api, "_llm_available", lambda _: _async_false())
    monkeypatch.setattr(api, "_load_runtime", lambda _: (FakeRetriever(), {}, 0.58))
    with TestClient(api.app) as client:
        response = client.post("/api/chat", json={"message": "Câu hỏi"})

    names = _event_names(response.text)
    assert names == [
        "meta",
        "status",
        "status",
        "status",
        "status",
        "sources",
        "notice",
        "final",
    ]
    assert "llm_unavailable" in response.text
    lines = response.text.splitlines()
    meta_index = lines.index("event: meta")
    meta = json.loads(
        next(line[6:] for line in lines[meta_index + 1 :] if line.startswith("data: "))
    )
    status_data = []
    for index, line in enumerate(lines):
        if line == "event: status":
            status_data.append(json.loads(lines[index + 1][6:]))
    assert [(event["step"], event["state"]) for event in status_data] == [
        ("retrieve", "start"),
        ("retrieve", "done"),
        ("rerank", "start"),
        ("rerank", "done"),
    ]
    final_index = lines.index("event: final")
    final_data = next(line[6:] for line in lines[final_index + 1 :] if line.startswith("data: "))
    assert json.loads(final_data)["answer"] == "Đã tìm thấy các điều luật liên quan."
    with TestClient(api.app) as client:
        conversation = client.get(f"/api/conversations/{meta['conversation_id']}").json()
    assert [message["role"] for message in conversation["messages"]] == ["user", "assistant"]
    assert conversation["messages"][1]["id"] == meta["assistant_message_id"]


async def _async_false() -> bool:
    return False
