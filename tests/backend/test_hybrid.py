import math

import pytest

from legalrag.retrieval.hybrid import rrf_fuse
from legalrag.retrieval.reranker import Reranker


def test_rrf_fuses_rankings_with_hand_calculated_scores_and_unique_chunks(tmp_path) -> None:
    fused = rrf_fuse(
        [[4, 8, 4], [8, 4, 9]],
        rrf_k=60,
    )

    assert fused == [
        (4, 1 / 61 + 1 / 62),
        (8, 1 / 61 + 1 / 62),
        (9, 1 / 63),
    ]
    assert rrf_fuse([[4, 8, 9]], limit=2) == [
        (4, 1 / 61),
        (8, 1 / 62),
    ]


def test_rrf_rejects_invalid_cutoffs() -> None:
    with pytest.raises(ValueError, match="rrf_k"):
        rrf_fuse([[1]], rrf_k=-1)
    with pytest.raises(ValueError, match="limit"):
        rrf_fuse([[1]], limit=0)


class _FakeCrossEncoder:
    def __init__(self) -> None:
        self.calls: list[list[tuple[str, str]]] = []

    def predict(
        self,
        pairs: list[tuple[str, str]],
        *,
        batch_size: int,
        show_progress_bar: bool,
    ) -> list[float]:
        self.calls.append(pairs)
        return [0.0, math.log(3)] * (len(pairs) // 2) + ([0.0] if len(pairs) % 2 else [])


def test_reranker_sigmoid_scores_and_cache_are_stable(tmp_path) -> None:
    model_path = tmp_path / "model"
    model_path.mkdir()
    (model_path / "weights.bin").write_bytes(b"fake")
    model = _FakeCrossEncoder()
    reranker = Reranker(
        model_path,
        tmp_path / "cache",
        max_length=384,
        batch_size=4,
        model=model,
    )
    chunks = [
        {"chunk_id": "law|1|0", "title": "Article", "text": "first"},
        {"chunk_id": "law|1|1", "title": "Article", "text": "second"},
    ]

    try:
        first = reranker.score("query", chunks)
        second = reranker.score("query", chunks)
    finally:
        reranker.close()

    assert first == pytest.approx([0.5, 0.75])
    assert second == first
    assert len(model.calls) == 1
    assert model.calls[0] == [
        ("query", "Article\nfirst"),
        ("query", "Article\nsecond"),
    ]
