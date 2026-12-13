import runpy
from pathlib import Path

import pytest

_format_table = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "scripts" / "run_retrieval_experiment.py")
)["_format_table"]


def test_experiment_table_formats_metrics_to_four_decimal_places() -> None:
    table = _format_table(
        "## E1",
        [],
        [("hybrid", {"hit@1": 0.62, "mrr": 0.7247539682539685})],
        200,
        [
            {
                "metadata": {
                    "corpus_size": "small",
                    "article_count": 11951,
                    "chunk_count": 16070,
                    "embedding_model": "multilingual-e5-small",
                    "reranker_model": "bge-reranker-v2-m3",
                    "rerank": False,
                    "rerank_top_n": 10,
                    "seed": 42,
                    "run_date": "2026-12-13",
                },
                "latency": {"mean_seconds": 0.0012, "p95_seconds": 0.0016},
            }
        ],
    )

    assert "| small | 11951 | 16070 |" in table
    assert "hit@1 count/200" in table
    assert "| hybrid | 0.6200 | 124 | 0.7248 | 0.0012 | 0.0016 |" in table
    assert "metrics rounded to four decimal places" in table


def test_experiment_table_rejects_non_finite_metrics() -> None:
    with pytest.raises(ValueError, match="finite"):
        _format_table("## E1", [], [("hybrid", {"mrr": float("nan")})], 1)
