import math

import pytest

from legalrag.evaluation.retrieval_metrics import aggregate_metrics, query_metrics
from legalrag.evaluation.run_experiment import validate_split


def test_query_metrics_counts_equivalent_articles_and_ranks_by_article() -> None:
    gold = [("law-a", "1"), ("law-a", "2")]
    equivalents = {("law-a", "1"): {("law-a", "1"), ("law-alias", "1")}}

    metrics = query_metrics(
        [("law-x", "9"), ("law-alias", "1"), ("law-a", "2")],
        gold,
        equivalents,
        ks=(1, 2, 3),
    )

    assert metrics["hit@1"] == 0.0
    assert metrics["recall@1"] == 0.0
    assert metrics["recall@2"] == 0.5
    assert metrics["recall@3"] == 1.0
    assert metrics["mrr"] == 0.5
    expected_ndcg = (1 / math.log2(3) + 1 / math.log2(4)) / (1 + 1 / math.log2(3))
    assert metrics["ndcg@10"] == pytest.approx(expected_ndcg)
    assert aggregate_metrics([metrics, metrics]) == metrics


def test_official_test_split_requires_final_guard() -> None:
    with pytest.raises(ValueError, match="requires --final"):
        validate_split("test", final=False)

    validate_split("test", final=True)


def test_final_guard_is_rejected_for_non_test_splits() -> None:
    with pytest.raises(ValueError, match="only valid"):
        validate_split("dev", final=True)
