"""Validation for externally prepared multi-turn conversation candidates."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from legalrag.data.conversations import _passes_followup

TURN_TYPES = ("standalone", "follow_up", "topic_switch", "out_of_scope")


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc.msg}") from exc
            if not isinstance(row, dict):
                raise TypeError(f"{path}:{line_number}: each JSONL record must be an object.")
            rows.append(row)
    return rows


def _article_keys(value: Any) -> set[tuple[str, str]] | None:
    if not isinstance(value, list):
        return None
    result: set[tuple[str, str]] = set()
    for article in value:
        if not isinstance(article, dict):
            return None
        law_key = article.get("law_key")
        article_id = article.get("article_id")
        if not isinstance(law_key, str) or not isinstance(article_id, str):
            return None
        result.add((law_key, article_id))
    return result


def _qid_map(rows: list[dict[str, Any]], source_name: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        qid = row.get("qid")
        if isinstance(qid, str) and qid:
            if qid in result:
                raise ValueError(f"{source_name} contains duplicate qid {qid}.")
            result[qid] = row
    return result


def validate_candidates(
    candidates: list[dict[str, Any]],
    *,
    dev_questions: list[dict[str, Any]],
    test_questions: list[dict[str, Any]],
    oos_questions: list[dict[str, Any]],
    small_articles: list[dict[str, Any]],
) -> dict[str, Any]:
    issues: list[dict[str, str]] = []

    def add_issue(conv_id: str, turn: str, reason: str) -> None:
        issues.append({"conv_id": conv_id, "turn": turn, "reason": reason})

    sources = {
        "dev": _qid_map(dev_questions, "filtered dev pool"),
        "test": _qid_map(test_questions, "test300"),
    }
    oos_by_qid = _qid_map(oos_questions, "OOS questions")
    corpus_keys = {
        (str(article.get("law_key", "")), str(article.get("article_id", "")))
        for article in small_articles
    }
    split_counts = {"dev": 0, "test": 0}
    seen_conv_ids: set[str] = set()
    source_splits: dict[str, set[str]] = {}
    seen_followups: set[str] = set()

    if len(candidates) != 60:
        add_issue("<dataset>", "dataset", f"Expected 60 candidates; found {len(candidates)}.")

    for candidate in candidates:
        raw_id = candidate.get("conv_id")
        conv_id = raw_id if isinstance(raw_id, str) and raw_id else "<missing-conv-id>"
        if conv_id in seen_conv_ids:
            add_issue(conv_id, "conversation", "Duplicate conv_id.")
        seen_conv_ids.add(conv_id)

        split = candidate.get("split")
        if not isinstance(split, str) or split not in split_counts:
            add_issue(conv_id, "conversation", "split must be dev or test.")
            continue
        split_counts[split] += 1

        turns = candidate.get("turns")
        if not isinstance(turns, list) or len(turns) != 4:
            add_issue(conv_id, "conversation", "Expected exactly four turns.")
            continue
        turn_types = [turn.get("turn_type") if isinstance(turn, dict) else None for turn in turns]
        if tuple(turn_types) != TURN_TYPES:
            add_issue(conv_id, "conversation", f"Turn order must be {', '.join(TURN_TYPES)}.")

        provenance = candidate.get("provenance")
        if not isinstance(provenance, dict):
            add_issue(conv_id, "provenance", "provenance must be an object.")
            provenance = {}
        model_name = provenance.get("model")
        if not isinstance(model_name, str) or not model_name.strip():
            add_issue(conv_id, "provenance", "model must identify the generation model.")
        elif provenance.get("gguf_file") is None and provenance.get("temperature") is None:
            if "GPT-6.2" not in model_name or "ChatGPT" not in model_name:
                add_issue(
                    conv_id,
                    "provenance",
                    "External provenance must identify ChatGPT GPT-6.2.",
                )
        elif not isinstance(provenance.get("gguf_file"), dict):
            add_issue(conv_id, "provenance", "Local-model provenance requires gguf_file metadata.")
        if not isinstance(provenance.get("selection_method"), str):
            add_issue(
                conv_id, "provenance", "selection_method must describe candidate construction."
            )
        if provenance.get("filter_version") != 1:
            add_issue(
                conv_id, "provenance", "filter_version must identify the existing automatic filter."
            )
        if not isinstance(provenance.get("source_qids"), list):
            add_issue(conv_id, "provenance", "source_qids must be a list.")
        if provenance.get("review_status", "pending") not in {"pending", "unreviewed"}:
            add_issue(conv_id, "provenance", "Candidate must not be marked human-reviewed.")

        source_qids = provenance.get("source_qids")
        legal_rows: list[dict[str, Any] | None] = [None, None, None]
        if not isinstance(source_qids, list) or len(source_qids) != 3:
            add_issue(conv_id, "provenance", "source_qids must contain three legal-question qids.")
            source_qids = []
        else:
            if len({qid for qid in source_qids if isinstance(qid, str)}) != 3:
                add_issue(conv_id, "provenance", "source_qids must be three distinct qids.")
            for position, qid in enumerate(source_qids):
                if not isinstance(qid, str):
                    add_issue(conv_id, f"turn:{position + 1}", "source qid must be a string.")
                    continue
                source_splits.setdefault(qid, set()).add(split)
                source_row = sources[split].get(qid)
                if source_row is None:
                    source_name = "filtered pool" if split == "dev" else "test300"
                    add_issue(
                        conv_id,
                        f"turn:{position + 1}",
                        f"source qid {qid} is not in the {split} {source_name}.",
                    )
                else:
                    legal_rows[position] = source_row

        for position, (turn, source_row) in enumerate(zip(turns[:3], legal_rows, strict=True)):
            turn_name = TURN_TYPES[position]
            if not isinstance(turn, dict):
                add_issue(conv_id, turn_name, "turn must be an object.")
                continue
            user = turn.get("user")
            standalone = turn.get("gold_standalone")
            labels = _article_keys(turn.get("gold_articles"))
            if not isinstance(user, str) or not user.strip():
                add_issue(conv_id, turn_name, "user must be a non-empty string.")
            if not isinstance(standalone, str) or not standalone.strip():
                add_issue(conv_id, turn_name, "gold_standalone must be a non-empty string.")
            if labels is None:
                add_issue(
                    conv_id,
                    turn_name,
                    "gold_articles must be a list of law_key/article_id objects.",
                )
            if source_row is None:
                continue
            source_text = source_row.get("text")
            source_labels = _article_keys(source_row.get("gold"))
            if not isinstance(source_text, str) or not isinstance(source_labels, set):
                add_issue(conv_id, turn_name, "source question has invalid text or gold schema.")
                continue
            if standalone != source_text:
                add_issue(conv_id, turn_name, "gold_standalone does not match the source qid text.")
            if labels != source_labels:
                add_issue(conv_id, turn_name, "gold_articles do not match the source qid labels.")
            if not labels or not labels.issubset(corpus_keys):
                add_issue(conv_id, turn_name, "gold_articles are missing from the small corpus.")
            if position in (0, 2) and user != source_text:
                add_issue(conv_id, turn_name, "user text does not match the source qid text.")

        first, second, topic = legal_rows
        if first is not None and second is not None:
            first_gold = _article_keys(first.get("gold")) or set()
            second_gold = _article_keys(second.get("gold")) or set()
            if (
                first_gold
                and second_gold
                and not (
                    {law_key for law_key, _ in first_gold} & {law_key for law_key, _ in second_gold}
                )
            ):
                add_issue(
                    conv_id, "follow_up", "The two legal source questions do not share a law_key."
                )
        if first is not None and topic is not None:
            first_gold = _article_keys(first.get("gold")) or set()
            topic_gold = _article_keys(topic.get("gold")) or set()
            if (
                first_gold
                and topic_gold
                and (
                    {law_key for law_key, _ in first_gold} & {law_key for law_key, _ in topic_gold}
                )
            ):
                add_issue(
                    conv_id, "topic_switch", "Topic-switch source must use a different law_key."
                )

        if isinstance(turns[1], dict):
            followup = turns[1].get("user")
            previous = turns[0].get("user") if isinstance(turns[0], dict) else ""
            current = turns[1].get("gold_standalone")
            if isinstance(followup, str) and isinstance(previous, str) and isinstance(current, str):
                if not _passes_followup(followup, previous, current):
                    add_issue(conv_id, "follow_up", "Follow-up fails the automatic filter.")
                followup_key = followup.casefold()
                if followup_key in seen_followups:
                    add_issue(
                        conv_id, "follow_up", "Duplicate follow-up text in candidate dataset."
                    )
                seen_followups.add(followup_key)

        oos_qid = provenance.get("oos_qid")
        oos_row = oos_by_qid.get(oos_qid) if isinstance(oos_qid, str) else None
        expected_oos_split = "cal" if split == "dev" else "eval"
        if oos_row is None:
            add_issue(conv_id, "out_of_scope", f"oos_qid {oos_qid!r} is not valid.")
        else:
            if oos_row.get("kind") not in {"held_out_law", "off_topic"}:
                add_issue(conv_id, "out_of_scope", "OOS source kind is not supported.")
            if oos_row.get("oos_split") != expected_oos_split:
                add_issue(
                    conv_id,
                    "out_of_scope",
                    f"OOS source must belong to oos_{expected_oos_split}.",
                )
            if provenance.get("oos_split") != expected_oos_split:
                add_issue(
                    conv_id,
                    "out_of_scope",
                    f"provenance oos_split must be {expected_oos_split}.",
                )
            out_turn = turns[3]
            if isinstance(out_turn, dict):
                if out_turn.get("user") != oos_row.get("text"):
                    add_issue(
                        conv_id, "out_of_scope", "user text does not match the OOS source qid."
                    )
                if out_turn.get("gold_standalone") != oos_row.get("text"):
                    add_issue(
                        conv_id,
                        "out_of_scope",
                        "gold_standalone does not match the OOS source qid.",
                    )
                if _article_keys(out_turn.get("gold_articles")) != set():
                    add_issue(
                        conv_id, "out_of_scope", "Out-of-scope turn must have no gold articles."
                    )

    for split, expected in (("dev", 18), ("test", 42)):
        if split_counts[split] != expected:
            add_issue(
                "<dataset>",
                "dataset",
                f"Expected {expected} {split} conversations; found {split_counts[split]}.",
            )
    for qid, splits in source_splits.items():
        if len(splits) > 1:
            add_issue("<dataset>", "source_qids", f"source qid {qid} is shared by dev and test.")

    return {
        "candidate_count": len(candidates),
        "split_counts": split_counts,
        "valid": not issues,
        "issue_count": len(issues),
        "issues": issues,
    }
