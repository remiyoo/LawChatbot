import json

import pytest

from legalrag.data.conversation_review import (
    export_if_complete,
    load_progress,
    run_review,
)
from legalrag.data.conversation_validation import validate_candidates


def _question(qid, law_key, article_id, text):
    return {
        "qid": qid,
        "text": text,
        "gold": [{"law_key": law_key, "article_id": article_id}],
    }


def _candidate_dataset():
    dev = [
        _question("d1", "law-a", "1", "Câu hỏi dev thứ nhất?"),
        _question("d2", "law-a", "2", "Câu hỏi dev thứ hai?"),
        _question("d3", "law-b", "1", "Câu hỏi dev đổi chủ đề?"),
    ]
    test = [
        _question("t1", "law-c", "1", "Câu hỏi test thứ nhất?"),
        _question("t2", "law-c", "2", "Câu hỏi test thứ hai?"),
        _question("t3", "law-d", "1", "Câu hỏi test đổi chủ đề?"),
    ]
    oos = [
        {
            "qid": "o-cal",
            "text": "Hôm nay thời tiết thế nào?",
            "kind": "off_topic",
            "oos_split": "cal",
        },
        {
            "qid": "o-eval",
            "text": "Màu sắc yêu thích là gì?",
            "kind": "off_topic",
            "oos_split": "eval",
        },
    ]
    candidates = []
    for index in range(60):
        split = "dev" if index < 18 else "test"
        questions = dev if split == "dev" else test
        qids = ["d1", "d2", "d3"] if split == "dev" else ["t1", "t2", "t3"]
        first, second, topic = questions
        oos_row = oos[0] if split == "dev" else oos[1]
        candidates.append(
            {
                "conv_id": f"conv-{index:02}",
                "split": split,
                "turns": [
                    {
                        "user": first["text"],
                        "turn_type": "standalone",
                        "gold_standalone": first["text"],
                        "gold_articles": first["gold"],
                    },
                    {
                        "user": f"Còn trường hợp thứ {index} được giải quyết ra sao?",
                        "turn_type": "follow_up",
                        "gold_standalone": second["text"],
                        "gold_articles": second["gold"],
                    },
                    {
                        "user": topic["text"],
                        "turn_type": "topic_switch",
                        "gold_standalone": topic["text"],
                        "gold_articles": topic["gold"],
                    },
                    {
                        "user": oos_row["text"],
                        "turn_type": "out_of_scope",
                        "gold_standalone": oos_row["text"],
                        "gold_articles": [],
                    },
                ],
                "provenance": {
                    "source_qids": qids,
                    "model": "GPT-6.2 (ChatGPT)",
                    "gguf_file": None,
                    "temperature": None,
                    "filter_version": 1,
                    "oos_qid": oos_row["qid"],
                    "oos_split": oos_row["oos_split"],
                    "selection_method": "external LLM-assisted pairing",
                    "review_status": "pending",
                },
            }
        )
    articles = [
        {"law_key": law_key, "article_id": article_id}
        for law_key, article_id in (
            ("law-a", "1"),
            ("law-a", "2"),
            ("law-b", "1"),
            ("law-c", "1"),
            ("law-c", "2"),
            ("law-d", "1"),
        )
    ]
    return candidates, dev, test, oos, articles


def test_external_provenance_and_source_gold_validate() -> None:
    candidates, dev, test, oos, articles = _candidate_dataset()

    report = validate_candidates(
        candidates,
        dev_questions=dev,
        test_questions=test,
        oos_questions=oos,
        small_articles=articles,
    )

    assert report["valid"] is True
    assert report["split_counts"] == {"dev": 18, "test": 42}
    assert report["issue_count"] == 0


def test_validation_rejects_split_leakage_and_gold_mismatch() -> None:
    candidates, dev, test, oos, articles = _candidate_dataset()
    candidates[18]["provenance"]["source_qids"][2] = "d3"
    candidates[0]["turns"][1]["gold_articles"] = [{"law_key": "law-b", "article_id": "1"}]
    candidates[1]["provenance"]["model"] = "GPT-5"

    report = validate_candidates(
        candidates,
        dev_questions=dev,
        test_questions=test,
        oos_questions=oos,
        small_articles=articles,
    )
    issue_tuples = {
        (issue["conv_id"], issue["turn"], issue["reason"]) for issue in report["issues"]
    }

    assert ("conv-18", "turn:3", "source qid d3 is not in the test test300.") in issue_tuples
    assert (
        "conv-00",
        "follow_up",
        "gold_articles do not match the source qid labels.",
    ) in issue_tuples
    assert (
        "conv-01",
        "provenance",
        "External provenance must identify ChatGPT GPT-6.2.",
    ) in issue_tuples
    assert any("shared by dev and test" in issue["reason"] for issue in report["issues"])


def test_review_resume_preserves_progress_without_auto_approval(tmp_path) -> None:
    candidates, _, _, _, _ = _candidate_dataset()
    progress_path = tmp_path / "progress.json"
    state = load_progress(progress_path, "same-input")
    commands = iter(["s", "q"])

    outcome = run_review(
        candidates[:3],
        {},
        state,
        progress_path=progress_path,
        output_path=tmp_path / "final.jsonl",
        input_fn=lambda _prompt: next(commands),
    )
    resumed = load_progress(progress_path, "same-input")

    assert outcome == "paused"
    assert resumed["cursor"] == 1
    assert resumed["decisions"] == {}
    with pytest.raises(ValueError, match="Candidate dataset changed"):
        load_progress(progress_path, "different-input")


def test_review_edit_accept_and_discard_reasons_persist(tmp_path) -> None:
    candidates, _, _, _, _ = _candidate_dataset()
    progress_path = tmp_path / "progress.json"
    output_path = tmp_path / "final.jsonl"
    state = load_progress(progress_path, "same-input")
    commands = iter(
        [
            "e",
            "Còn trường hợp đó được giải quyết như thế nào?",
            "Clarified antecedent",
            "q",
        ]
    )

    assert (
        run_review(
            candidates[:1],
            {},
            state,
            progress_path=progress_path,
            output_path=output_path,
            input_fn=lambda _prompt: next(commands),
        )
        == "paused"
    )
    pending = load_progress(progress_path, "same-input")
    assert pending["decisions"]["conv-00"]["edited_follow_up"]
    assert pending["decisions"]["conv-00"]["edit_reason"] == "Clarified antecedent"
    assert pending["decisions"]["conv-00"].get("status") is None

    assert (
        run_review(
            candidates[:1],
            {},
            pending,
            progress_path=progress_path,
            output_path=output_path,
            input_fn=lambda _prompt: "a",
        )
        == "incomplete"
    )
    accepted = load_progress(progress_path, "same-input")
    assert accepted["decisions"]["conv-00"]["status"] == "accepted"
    assert accepted["decisions"]["conv-00"]["edited_follow_up"]

    rejected_state = load_progress(tmp_path / "discard.json", "same-input")
    discard_commands = iter(["d", "Wrong topic-switch source"])
    assert (
        run_review(
            candidates[1:2],
            {},
            rejected_state,
            progress_path=tmp_path / "discard.json",
            output_path=tmp_path / "unused.jsonl",
            input_fn=lambda _prompt: next(discard_commands),
        )
        == "incomplete"
    )
    rejected = load_progress(tmp_path / "discard.json", "same-input")
    assert rejected["decisions"]["conv-01"]["status"] == "rejected"
    assert rejected["decisions"]["conv-01"]["reason"] == "Wrong topic-switch source"


def test_review_export_requires_manual_split_targets_and_keeps_source_unchanged(tmp_path) -> None:
    candidates, _, _, _, _ = _candidate_dataset()
    decisions = {}
    for index, candidate in enumerate(candidates):
        target = 6 if candidate["split"] == "dev" else 14
        count = sum(
            item["status"] == "accepted"
            for item in decisions.values()
            if item["split"] == candidate["split"]
        )
        if count < target:
            decisions[candidate["conv_id"]] = {
                "status": "accepted",
                "split": candidate["split"],
                "reviewed_at": "2026-12-15T00:00:00+00:00",
            }
    state = {"decisions": decisions}
    output = tmp_path / "conversations.jsonl"
    original_follow_up = candidates[0]["turns"][1]["user"]

    assert export_if_complete(candidates, state, output) is True
    exported = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert len(exported) == 20
    assert all(item["human_review"]["status"] == "accepted" for item in exported)
    assert candidates[0]["turns"][1]["user"] == original_follow_up
