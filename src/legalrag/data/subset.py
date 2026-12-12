"""Build deterministic corpus subsets without held-out laws."""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from legalrag.data.parse_corpus import fold
from legalrag.utils.io import write_jsonl


def _article_key(article: Mapping[str, Any]) -> tuple[str, str]:
    return str(article["law_key"]), str(article["article_id"])


def _gold_keys(question: Mapping[str, Any]) -> set[tuple[str, str]]:
    return {(str(label["law_key"]), str(label["article_id"])) for label in question["gold"]}


def _alias_law_key(alias_id: str) -> str:
    if "+" not in alias_id:
        raise ValueError(f"Alias id is not '<law_id>+<article_id>': {alias_id!r}")
    return fold(alias_id.rsplit("+", 1)[0])


def build_corpus_subsets(
    articles: list[dict[str, Any]],
    test_questions: list[dict[str, Any]],
    dev_questions: list[dict[str, Any]],
    tiny_questions: list[dict[str, Any]],
    heldout_law_keys: set[str],
    output_root: str | Path,
    seed: int,
    tiny_article_count: int,
    small_noise_law_fraction: float,
) -> dict[str, Any]:
    """Write tiny/small corpora and return measured minimum and selected sizes."""
    excluded_law_keys = set(heldout_law_keys)
    aliases_by_law: dict[str, set[str]] = defaultdict(set)
    for article in articles:
        law_key = str(article["law_key"])
        alias_keys = {_alias_law_key(str(alias_id)) for alias_id in article.get("alias_ids", [])}
        for related_key in alias_keys:
            aliases_by_law[law_key].add(related_key)
            aliases_by_law[related_key].add(law_key)
    frontier = list(heldout_law_keys)
    while frontier:
        law_key = frontier.pop()
        for alias_key in aliases_by_law[law_key] - excluded_law_keys:
            excluded_law_keys.add(alias_key)
            frontier.append(alias_key)

    available_articles = [
        article for article in articles if article["law_key"] not in excluded_law_keys
    ]
    articles_by_key = {_article_key(article): article for article in available_articles}
    if len(articles_by_key) != len(available_articles):
        raise ValueError("Corpus contains duplicate (law_key, article_id) keys.")

    required_keys = {
        label for question in [*test_questions, *dev_questions] for label in _gold_keys(question)
    }
    if any(law_key in excluded_law_keys for law_key, _ in required_keys):
        raise ValueError("Dev/test labels contain a held-out law or alias.")
    missing = required_keys - articles_by_key.keys()
    if missing:
        raise ValueError(
            f"Dev/test labels are absent from the available corpus: {sorted(missing)[:5]}"
        )

    required_laws = {law_key for law_key, _ in required_keys}
    minimum_articles = [
        article for article in available_articles if article["law_key"] in required_laws
    ]
    other_laws = sorted({str(article["law_key"]) for article in available_articles} - required_laws)
    noise_law_count = round(len(required_laws) * small_noise_law_fraction)
    if noise_law_count > len(other_laws):
        raise ValueError("Not enough non-held-out laws to add the configured small-corpus noise.")
    random.Random(seed).shuffle(other_laws)
    noise_laws = set(other_laws[:noise_law_count])
    small_articles = [
        article
        for article in available_articles
        if article["law_key"] in required_laws | noise_laws
    ]

    tiny_required_keys = {label for question in tiny_questions for label in _gold_keys(question)}
    if any(law_key in excluded_law_keys for law_key, _ in tiny_required_keys):
        raise ValueError("Tiny test labels contain a held-out law or alias.")
    missing_tiny = tiny_required_keys - articles_by_key.keys()
    if missing_tiny:
        raise ValueError(
            f"Tiny test labels are absent from the available corpus: {sorted(missing_tiny)[:5]}"
        )
    if len(tiny_required_keys) > tiny_article_count:
        raise ValueError(
            f"Tiny test labels require {len(tiny_required_keys)} articles, "
            f"exceeding the configured limit {tiny_article_count}."
        )

    tiny_candidates = [key for key in sorted(articles_by_key) if key not in tiny_required_keys]
    random.Random(seed + 1).shuffle(tiny_candidates)
    tiny_keys = tiny_required_keys | set(
        tiny_candidates[: tiny_article_count - len(tiny_required_keys)]
    )
    if len(tiny_keys) != tiny_article_count:
        raise ValueError("Not enough non-held-out articles to build the configured tiny corpus.")

    output = Path(output_root)
    write_jsonl(
        output / "tiny" / "articles.jsonl",
        (articles_by_key[key] for key in sorted(tiny_keys)),
    )
    write_jsonl(output / "tiny" / "questions.jsonl", sorted(tiny_questions, key=lambda q: q["qid"]))
    write_jsonl(
        output / "small" / "articles.jsonl",
        sorted(small_articles, key=lambda article: _article_key(article)),
    )

    return {
        "heldout_excluded_law_keys": sorted(excluded_law_keys),
        "heldout_alias_law_key_count": len(excluded_law_keys - heldout_law_keys),
        "small_minimum_law_count": len(required_laws),
        "small_minimum_article_count": len(minimum_articles),
        "small_noise_law_count": len(noise_laws),
        "small_noise_law_keys": sorted(noise_laws),
        "small_law_count": len(required_laws | noise_laws),
        "small_article_count": len(small_articles),
        "tiny_article_count": len(tiny_keys),
        "tiny_question_count": len(tiny_questions),
    }
