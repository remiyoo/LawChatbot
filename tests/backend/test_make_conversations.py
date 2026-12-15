import json

import pytest

from legalrag.data.conversations import generate


class FakeClient:
    def __init__(self, value='{"follow_up":"Còn quy định đó áp dụng ra sao?"}'):
        self.value = value
        self.calls = 0

    def chat(self, messages, **kwargs):
        self.calls += 1
        assert kwargs["json_mode"] is True
        return self.value


def _write_jsonl(path, rows):
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def _question(qid, law, text):
    return {"qid": qid, "text": text, "gold": [{"law_key": law, "article_id": "1"}]}


def test_generate_filters_and_resumes_without_duplicate_candidates(tmp_path) -> None:
    pool_path = tmp_path / "pool.jsonl"
    test_path = tmp_path / "test.jsonl"
    oos_path = tmp_path / "oos.jsonl"
    output_path = tmp_path / "conversations.jsonl"
    _write_jsonl(
        pool_path,
        [
            _question("p1", "law-a", "Câu hỏi thứ nhất về quy định lao động?"),
            _question("p2", "law-a", "Câu hỏi thứ hai về quyền lợi người lao động?"),
            _question("p3", "law-b", "Câu hỏi khác về quyền sử dụng đất?"),
        ],
    )
    _write_jsonl(test_path, [_question("t1", "law-c", "Câu hỏi test thứ nhất?")])
    _write_jsonl(
        oos_path, [{"qid": "o1", "kind": "off_topic", "text": "Hôm nay thời tiết thế nào?"}]
    )
    client = FakeClient()
    kwargs = {
        "pool_path": pool_path,
        "test_path": test_path,
        "oos_path": oos_path,
        "output_path": output_path,
        "client": client,
        "count": 1,
        "model": "fake-model",
        "gguf_file": {"name": "fake.gguf", "size_bytes": 1},
    }

    first = generate(**kwargs)
    resumed = generate(**kwargs)

    assert first["total"] == 1
    assert resumed == {"existing": 1, "generated": 0, "rejected": 0, "total": 1}
    assert client.calls == 1
    candidate = json.loads(output_path.read_text(encoding="utf-8").splitlines()[0])
    assert [turn["turn_type"] for turn in candidate["turns"]] == [
        "standalone",
        "follow_up",
        "topic_switch",
        "out_of_scope",
    ]


def test_generate_fails_loudly_when_all_outputs_fail_filters(tmp_path) -> None:
    pool_path = tmp_path / "pool.jsonl"
    test_path = tmp_path / "test.jsonl"
    oos_path = tmp_path / "oos.jsonl"
    _write_jsonl(
        pool_path,
        [
            _question("p1", "law-a", "Câu một hỏi về quy định?"),
            _question("p2", "law-a", "Câu hai hỏi về quyền lợi?"),
            _question("p3", "law-b", "Câu hỏi khác về đất đai?"),
        ],
    )
    _write_jsonl(test_path, [])
    _write_jsonl(oos_path, [{"qid": "o1", "kind": "off_topic", "text": "Trời hôm nay thế nào?"}])
    with pytest.raises(RuntimeError, match="failed filtering"):
        generate(
            pool_path=pool_path,
            test_path=test_path,
            oos_path=oos_path,
            output_path=tmp_path / "raw.jsonl",
            client=FakeClient('{"follow_up":"Luật lao động quy định thế nào?"}'),
            count=1,
            model="fake",
            gguf_file={"name": "fake.gguf", "size_bytes": 1},
        )


def test_topic_switch_uses_only_questions_from_the_candidate_split(tmp_path) -> None:
    pool_path = tmp_path / "pool.jsonl"
    test_path = tmp_path / "test.jsonl"
    oos_path = tmp_path / "oos.jsonl"
    output_path = tmp_path / "conversations.jsonl"
    _write_jsonl(
        pool_path,
        [
            _question("p1", "law-a", "Câu hỏi dev đầu tiên về lao động?"),
            _question("p2", "law-a", "Câu hỏi dev tiếp theo về lao động?"),
            _question("p3", "law-b", "Câu hỏi dev khác về đất đai?"),
        ],
    )
    _write_jsonl(
        test_path,
        [
            _question("t1", "law-c", "Câu hỏi test đầu tiên về nhà ở?"),
            _question("t2", "law-c", "Câu hỏi test tiếp theo về nhà ở?"),
            _question("t3", "law-d", "Câu hỏi test khác về giao thông?"),
        ],
    )
    _write_jsonl(oos_path, [{"qid": "o1", "kind": "off_topic", "text": "Hôm nay trời thế nào?"}])

    class DistinctFollowUps(FakeClient):
        def chat(self, messages, **kwargs):
            self.calls += 1
            follow_up = (
                "Còn trường hợp kế tiếp được xử lý như thế nào?"
                if self.calls == 1
                else "Trường hợp này có cách giải quyết nào khác?"
            )
            return json.dumps({"follow_up": follow_up}, ensure_ascii=False)

    result = generate(
        pool_path=pool_path,
        test_path=test_path,
        oos_path=oos_path,
        output_path=output_path,
        client=DistinctFollowUps(),
        count=2,
        model="fake-model",
        gguf_file={"name": "fake.gguf", "size_bytes": 1},
    )

    candidates = [json.loads(line) for line in output_path.read_text(encoding="utf-8").splitlines()]
    source_split = {"p1": "dev", "p2": "dev", "p3": "dev", "t1": "test", "t2": "test", "t3": "test"}
    assert result["total"] == 2
    assert {candidate["split"] for candidate in candidates} == {"dev", "test"}
    for candidate in candidates:
        assert all(
            source_split[qid] == candidate["split"]
            for qid in candidate["provenance"]["source_qids"]
        )
