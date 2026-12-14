"""Generate resumable candidate legal conversations using the local LLM."""

from __future__ import annotations

import hashlib
import itertools
import json
import random
import re
from pathlib import Path
from typing import Any

_LAW_REFERENCE = re.compile(
    r"\b(luật|nghị định|thông tư|quyết định|pháp lệnh)\b|\b\d{1,4}/\d{4}/",
    re.IGNORECASE,
)


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:20]


def _candidate_pairs(
    pool: list[dict[str, Any]], test: list[dict[str, Any]], seed: int
) -> list[tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]]]:
    randomizer = random.Random(seed)
    pairs: list[tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    for split_name, rows in (("dev", pool), ("test", test)):
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            gold = row.get("gold", [])
            if not gold:
                continue
            law_key = str(gold[0]["law_key"])
            grouped.setdefault(law_key, []).append(row)
        laws = sorted(grouped)
        randomizer.shuffle(laws)
        for law_key in laws:
            questions = sorted(grouped[law_key], key=lambda row: str(row["qid"]))
            for first, second in itertools.pairwise(questions):
                if first["qid"] != second["qid"]:
                    pairs.append((split_name, first, second, {"law_key": law_key}))
    randomizer.shuffle(pairs)
    return pairs


def _follow_up(client: Any, previous: str, current: str) -> str:
    prompt = (
        Path("prompts/gen_followup_vi.txt")
        .read_text(encoding="utf-8")
        .format(
            previous=previous,
            current=current,
        )
    )
    response = client.chat(
        [{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=128,
        json_mode=True,
    )
    try:
        value = json.loads(response)["follow_up"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ValueError("LLM output must be JSON with a follow_up string.") from exc
    if not isinstance(value, str):
        raise TypeError("follow_up must be a string.")
    return value.strip()


def _passes_followup(value: str, previous: str, current: str) -> bool:
    word_count = len(value.split())
    return (
        4 <= word_count <= 25
        and value.casefold() not in {previous.casefold(), current.casefold()}
        and not _LAW_REFERENCE.search(value)
    )


def _build_candidate(
    client: Any,
    split_name: str,
    first: dict[str, Any],
    second: dict[str, Any],
    topic_switch: dict[str, Any],
    out_of_scope: dict[str, Any],
    *,
    model: str,
    gguf_file: dict[str, Any],
) -> dict[str, Any]:
    follow_up = _follow_up(client, str(first["text"]), str(second["text"]))
    if not _passes_followup(follow_up, str(first["text"]), str(second["text"])):
        raise ValueError("Generated follow-up failed automatic filtering.")
    candidate_id = _digest(f"{split_name}:{first['qid']}:{second['qid']}")
    return {
        "conv_id": candidate_id,
        "split": split_name,
        "turns": [
            {
                "user": first["text"],
                "turn_type": "standalone",
                "gold_standalone": first["text"],
                "gold_articles": first["gold"],
            },
            {
                "user": follow_up,
                "turn_type": "follow_up",
                "gold_standalone": second["text"],
                "gold_articles": second["gold"],
            },
            {
                "user": topic_switch["text"],
                "turn_type": "topic_switch",
                "gold_standalone": topic_switch["text"],
                "gold_articles": topic_switch["gold"],
            },
            {
                "user": out_of_scope["text"],
                "turn_type": "out_of_scope",
                "gold_standalone": out_of_scope["text"],
                "gold_articles": [],
            },
            {
                "user": "Điều đó nằm ở đâu?",
                "turn_type": "meta",
                "gold_standalone": None,
                "gold_articles": second["gold"],
            },
        ],
        "provenance": {
            "source_qids": [first["qid"], second["qid"], topic_switch["qid"]],
            "model": model,
            "gguf_file": gguf_file,
            "temperature": 0,
            "filter_version": 1,
        },
    }


def generate(
    *,
    pool_path: str | Path,
    test_path: str | Path,
    oos_path: str | Path,
    output_path: str | Path,
    client: Any,
    count: int = 60,
    seed: int = 42,
    resume: bool = True,
    model: str,
    gguf_file: dict[str, Any],
) -> dict[str, int]:
    if count <= 0:
        raise ValueError("count must be positive.")
    output = Path(output_path)
    existing = read_jsonl(output) if resume and output.is_file() else []
    existing_ids = {str(item["conv_id"]) for item in existing}
    existing_followups = {
        str(turn["user"]).casefold()
        for item in existing
        for turn in item.get("turns", [])
        if turn.get("turn_type") == "follow_up"
    }
    pool = read_jsonl(pool_path)
    test = read_jsonl(test_path)
    oos = [row for row in read_jsonl(oos_path) if row.get("kind") == "off_topic"]
    if not oos:
        raise ValueError("No off-topic OOS question is available for candidate generation.")
    pairs = _candidate_pairs(pool, test, seed)
    if not pairs:
        raise ValueError("No eligible same-law question pairs are available.")
    other_questions = pool + test
    if not other_questions:
        raise ValueError("No question is available for a topic switch.")
    randomizer = random.Random(seed)
    randomizer.shuffle(other_questions)
    randomizer.shuffle(oos)
    passed = 0
    rejected = 0
    output.parent.mkdir(parents=True, exist_ok=True)
    mode = "a" if resume and output.exists() else "w"
    with output.open(mode, encoding="utf-8", newline="\n") as file:
        for index, (split_name, first, second, law) in enumerate(pairs):
            candidate_id = _digest(f"{split_name}:{first['qid']}:{second['qid']}")
            if candidate_id in existing_ids:
                continue
            switch = next(
                (
                    row
                    for row in other_questions
                    if str(row["gold"][0]["law_key"]) != law["law_key"]
                ),
                None,
            )
            if switch is None:
                raise ValueError("A different-law topic-switch question is unavailable.")
            out_of_scope = oos[index % len(oos)]
            try:
                candidate = _build_candidate(
                    client,
                    split_name,
                    first,
                    second,
                    switch,
                    out_of_scope,
                    model=model,
                    gguf_file=gguf_file,
                )
            except ValueError:
                rejected += 1
                continue
            followup_key = str(candidate["turns"][1]["user"]).casefold()
            if followup_key in existing_followups:
                rejected += 1
                continue
            file.write(json.dumps(candidate, ensure_ascii=False) + "\n")
            file.flush()
            existing_ids.add(candidate_id)
            existing_followups.add(followup_key)
            passed += 1
            if len(existing_ids) >= count:
                break
    total = len(existing) + passed
    if total < count:
        raise RuntimeError(
            f"Only {total} of {count} requested candidates are available; "
            f"{rejected} generated candidates failed filtering."
        )
    return {"existing": len(existing), "generated": passed, "rejected": rejected, "total": total}
