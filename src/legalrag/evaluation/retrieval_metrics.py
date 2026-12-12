"""Retrieval metrics computed over canonical law/article keys."""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any

ArticleKey = tuple[str, str]


def _as_key(value: Any) -> ArticleKey:
    if isinstance(value, dict):
        return str(value["law_key"]), str(value["article_id"])
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return str(value[0]), str(value[1])
    raise TypeError(f"Expected a law/article key, received {value!r}.")


def _equivalent_groups(
    gold: Iterable[ArticleKey],
    equivalence_map: dict[ArticleKey, set[ArticleKey]],
) -> list[set[ArticleKey]]:
    groups: list[set[ArticleKey]] = []
    seen: set[ArticleKey] = set()
    for raw_key in gold:
        key = _as_key(raw_key)
        if key in seen:
            continue
        group = set(equivalence_map.get(key, {key}))
        group.add(key)
        groups.append(group)
        seen.update(group)
    return groups


def query_metrics(
    ranked: Iterable[ArticleKey],
    gold: Iterable[ArticleKey],
    equivalence_map: dict[ArticleKey, set[ArticleKey]] | None = None,
    *,
    ks: tuple[int, ...] = (1, 5, 10),
) -> dict[str, float]:
    """Calculate Hit/Recall@k, MRR, and binary nDCG@10 for one query."""
    gold_keys = [_as_key(key) for key in gold]
    if not gold_keys:
        raise ValueError("Retrieval metrics require at least one gold article.")
    if any(k <= 0 for k in ks):
        raise ValueError("Metric cutoffs must be positive.")
    equivalences = equivalence_map or {}
    relevant_groups = _equivalent_groups(gold_keys, equivalences)
    ranks: dict[int, int] = {}
    for rank, raw_key in enumerate(ranked, start=1):
        key = _as_key(raw_key)
        for group_id, group in enumerate(relevant_groups):
            if group_id not in ranks and key in group:
                ranks[group_id] = rank
    result: dict[str, float] = {}
    for k in ks:
        hits = sum(rank <= k for rank in ranks.values())
        result[f"hit@{k}"] = float(hits > 0)
        result[f"recall@{k}"] = hits / len(relevant_groups)

    first_rank = min(ranks.values(), default=None)
    result["mrr"] = 1.0 / first_rank if first_rank is not None else 0.0
    dcg = sum(1.0 / math.log2(rank + 1) for rank in ranks.values() if rank <= 10)
    ideal_count = min(len(relevant_groups), 10)
    ideal_dcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_count + 1))
    result["ndcg@10"] = dcg / ideal_dcg if ideal_dcg else 0.0
    return result


def aggregate_metrics(
    rows: list[dict[str, float]],
) -> dict[str, float]:
    """Average per-query metrics without rounding."""
    if not rows:
        raise ValueError("Cannot aggregate an empty set of query metrics.")
    keys = rows[0].keys()
    if any(row.keys() != keys for row in rows):
        raise ValueError("Query metric rows do not share the same metric keys.")
    return {key: sum(row[key] for row in rows) / len(rows) for key in keys}
