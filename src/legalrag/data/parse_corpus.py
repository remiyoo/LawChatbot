"""Normalize the local Zalo legal retrieval dataset into the project JSONL schema."""

from __future__ import annotations

import hashlib
import json
import random
import re
import unicodedata
import warnings
from collections import defaultdict
from pathlib import Path
from typing import Any

from legalrag.data.download import verify_local_dataset
from legalrag.utils.io import read_jsonl, write_jsonl

EXPECTED_QUESTIONS = 3196
_YEAR = re.compile(r"(?:19|20)\d{2}")


def fold(value: str) -> str:
    """Fold Vietnamese diacritics and case for matching law identifiers."""
    decomposed = unicodedata.normalize("NFD", value.replace("đ", "d").replace("Đ", "D"))
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn").lower()


def _article_id(corpus_id: str) -> tuple[str, str, str]:
    if "+" not in corpus_id:
        raise ValueError(f"Corpus id is not '<law_id>+<article_id>': {corpus_id!r}")
    law_id, article_id = corpus_id.rsplit("+", 1)
    if not law_id or not article_id:
        raise ValueError(f"Corpus id is not '<law_id>+<article_id>': {corpus_id!r}")
    return law_id, fold(law_id), article_id


def _key(law_key: str, article_id: str) -> str:
    return f"{law_key}\t{article_id}"


def _content_hash(text: str) -> str:
    normalized = " ".join(unicodedata.normalize("NFC", text).split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _law_year(law_id: str, title: str) -> int | None:
    match = _YEAR.search(law_id) or _YEAR.search(title)
    return int(match.group()) if match else None


def _law_type(law_id: str) -> str:
    return law_id.rstrip("/").rsplit("/", 1)[-1].upper()


def _load_qrels(
    raw_root: Path,
) -> tuple[list[dict[str, Any]], dict[str, set[str]], dict[str, set[str]]]:
    records: list[dict[str, Any]] = []
    labels: dict[str, set[str]] = defaultdict(set)
    splits: dict[str, set[str]] = defaultdict(set)
    for split in ("train", "test"):
        for row in read_jsonl(raw_root / "qrels" / f"{split}.jsonl"):
            query_id = str(row["query-id"])
            corpus_id = str(row["corpus-id"])
            records.append(row)
            labels[query_id].add(corpus_id)
            splits[query_id].add(split)
    return records, labels, splits


def _pick_questions(
    questions: list[dict[str, Any]],
    article_limit: int,
    question_limit: int,
    seed: int,
) -> tuple[list[dict[str, Any]], set[str]]:
    candidates = list(questions)
    random.Random(seed).shuffle(candidates)
    selected: list[dict[str, Any]] = []
    article_keys: set[str] = set()
    for question in candidates:
        required = {_key(label["law_key"], label["article_id"]) for label in question["gold"]}
        if len(article_keys | required) > article_limit:
            continue
        selected.append(question)
        article_keys.update(required)
        if len(selected) == question_limit:
            break
    if len(selected) != question_limit:
        raise ValueError(
            f"Could not select {question_limit} questions whose gold labels fit in "
            f"{article_limit} articles."
        )
    return selected, article_keys


def _write_subset(
    data_root: Path,
    name: str,
    articles: list[dict[str, Any]],
    questions: list[dict[str, Any]],
    article_count: int,
    question_count: int,
    seed: int,
) -> None:
    selected_questions, required = _pick_questions(questions, article_count, question_count, seed)
    by_key = {_key(article["law_key"], article["article_id"]): article for article in articles}
    available = [key for key in by_key if key not in required]
    random.Random(seed).shuffle(available)
    if len(required) > article_count or len(available) < article_count - len(required):
        raise ValueError(f"Not enough corpus articles to produce data/{name}.")
    selected_keys = required | set(available[: article_count - len(required)])
    output = data_root / name
    write_jsonl(output / "articles.jsonl", (by_key[key] for key in sorted(selected_keys)))
    write_jsonl(
        output / "questions.jsonl",
        sorted(selected_questions, key=lambda question: question["qid"]),
    )


def _license_from_readme(raw_root: Path) -> str:
    readme = raw_root / "README.md"
    if not readme.is_file():
        return "Unverified: source README is not present locally."
    text = readme.read_text(encoding="utf-8")
    match = re.search(r"(?im)^license:\s*['\"]?([^'\"\r\n]+)", text)
    return (
        match.group(1).strip() if match else "Unverified: no license field found in source README."
    )


def _write_data_card(path: Path, summary: dict[str, Any]) -> None:
    lines = [
        "# Data card",
        "",
        "## Source and use",
        "",
        "- Dataset: `GreenNode/zalo-ai-legal-text-retrieval-vn` (MTEB/BEIR format).",
        "- Original source: Zalo AI Challenge 2021; retain both source attributions.",
        f"- License metadata: {summary['license_metadata']}",
        (
            "- Usage terms for the original Zalo AI Challenge data are not included in "
            "the staged dataset card; verify them before redistribution."
        ),
        "- Snapshot: legal texts through 2021; retrieval labels are dataset labels, not current legal advice.",
        "",
        "## Measured data summary",
        "",
        (
            "Counts below are generated from the normalized dataset and recorded in "
            "`results/data_summary.json`."
        ),
        "",
        f"- Corpus records before canonical-key merging: {summary['corpus_records_before_merge']}",
        f"- Articles after canonical-key merging: {summary['articles_after_merge']}",
        f"- Remaining duplicate-content groups: {summary['duplicate_content_groups_remaining']}",
        f"- Unique questions with labels: {summary['unique_labeled_questions']}",
        f"- Questions without labels: {summary['questions_without_labels']}",
        f"- Questions containing the penalty keyword: {summary['penalty_keyword_questions']}",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def prepare_dataset(
    data_root: str | Path = "data", results_root: str | Path = "results"
) -> dict[str, Any]:
    """Validate local source files, normalize corpus and labels, and emit deterministic subsets."""
    root = Path(data_root)
    raw_root = verify_local_dataset(root)
    source_rows = list(read_jsonl(raw_root / "corpus.jsonl"))
    _, raw_labels, official_splits = _load_qrels(raw_root)

    queries_by_id: dict[str, str] = {}
    for row in read_jsonl(raw_root / "queries.jsonl"):
        query_id = str(row["_id"])
        text = str(row["text"])
        prior = queries_by_id.setdefault(query_id, text)
        if prior != text:
            raise ValueError(f"Query id {query_id!r} has conflicting text values.")

    grouped: dict[str, list[tuple[str, str, str, dict[str, Any]]]] = defaultdict(list)
    preferred_law_ids: set[str] = set()
    for corpus_ids in raw_labels.values():
        for corpus_id in corpus_ids:
            law_id, _, _ = _article_id(corpus_id)
            preferred_law_ids.add(law_id)

    for row in source_rows:
        corpus_id = str(row["_id"])
        law_id, law_key, article_id = _article_id(corpus_id)
        grouped[_key(law_key, article_id)].append((law_id, corpus_id, article_id, row))

    articles: list[dict[str, Any]] = []
    raw_id_to_key: dict[str, str] = {}
    content_groups: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for key, candidates in grouped.items():
        preferred = [candidate for candidate in candidates if candidate[0] in preferred_law_ids]
        selected = min(preferred or candidates, key=lambda candidate: candidate[1])
        law_id, canonical_id, article_id, source = selected
        if "title" not in source or "text" not in source:
            raise ValueError(f"Corpus record {canonical_id!r} is missing title or text.")
        law_key = fold(law_id)
        aliases = sorted(candidate[1] for candidate in candidates if candidate[1] != canonical_id)
        article = {
            "law_id": law_id,
            "law_key": law_key,
            "article_id": article_id,
            "title": str(source["title"]),
            "text": str(source["text"]),
            "law_type": _law_type(law_id),
            "law_year": _law_year(law_id, str(source["title"])),
            "alias_ids": aliases,
        }
        articles.append(article)
        for _, raw_id, _, _ in candidates:
            raw_id_to_key[raw_id] = key
        content_groups[_content_hash(article["text"])].append((law_key, article_id))

    questions: list[dict[str, Any]] = []
    missing_queries = sorted(set(raw_labels) - set(queries_by_id))
    if missing_queries:
        raise ValueError(
            f"Qrels reference query ids absent from queries.jsonl: {missing_queries[:5]}"
        )
    for query_id in sorted(raw_labels):
        labels: set[tuple[str, str]] = set()
        for corpus_id in raw_labels[query_id]:
            key = raw_id_to_key.get(corpus_id)
            if key is None:
                raise ValueError(
                    f"Qrels label {corpus_id!r} is missing from the normalized corpus."
                )
            law_key, article_id = key.split("\t", 1)
            labels.add((law_key, article_id))
        if not labels:
            raise ValueError(f"Query {query_id!r} has no gold labels.")
        questions.append(
            {
                "qid": query_id,
                "text": " ".join(queries_by_id[query_id].split()),
                "gold": [
                    {"law_key": law_key, "article_id": article_id}
                    for law_key, article_id in sorted(labels)
                ],
                "split": "test" if "test" in official_splits[query_id] else "train",
                "official_split": "test" if "test" in official_splits[query_id] else "train",
                "has_penalty_word": "phạt" in queries_by_id[query_id].casefold(),
            }
        )

    article_keys = {_key(article["law_key"], article["article_id"]) for article in articles}
    if len(article_keys) != len(articles):
        raise ValueError("Normalized article keys are not unique.")
    for question in questions:
        if any(
            _key(label["law_key"], label["article_id"]) not in article_keys
            for label in question["gold"]
        ):
            raise ValueError(f"Question {question['qid']!r} references an absent article.")

    duplicate_groups = [sorted(group) for group in content_groups.values() if len(set(group)) > 1]
    processed = root / "processed"
    write_jsonl(
        processed / "articles.jsonl",
        sorted(articles, key=lambda item: (item["law_key"], item["article_id"])),
    )
    write_jsonl(processed / "questions.jsonl", questions)
    (processed / "equivalent_keys.json").write_text(
        json.dumps(duplicate_groups, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    _write_subset(root, "sample", articles, questions, 20, 10, 42)
    _write_subset(root, "tiny", articles, questions, 500, 30, 42)

    summary = {
        "corpus_records_before_merge": len(source_rows),
        "articles_after_merge": len(articles),
        "duplicate_content_groups_remaining": len(duplicate_groups),
        "unique_labeled_questions": len(questions),
        "questions_without_labels": sum(not question["gold"] for question in questions),
        "penalty_keyword_questions": sum(question["has_penalty_word"] for question in questions),
        "license_metadata": _license_from_readme(raw_root),
        "official_train_queries": sum(question["split"] == "train" for question in questions),
        "official_test_queries": sum(question["split"] == "test" for question in questions),
    }
    if len(questions) != EXPECTED_QUESTIONS:
        warnings.warn(
            f"Expected {EXPECTED_QUESTIONS} unique labeled questions; measured {len(questions)}.",
            stacklevel=2,
        )
    results = Path(results_root)
    results.mkdir(parents=True, exist_ok=True)
    (results / "data_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    measured_summary = json.loads((results / "data_summary.json").read_text(encoding="utf-8"))
    _write_data_card(Path("docs/data_card.md"), measured_summary)
    return summary
