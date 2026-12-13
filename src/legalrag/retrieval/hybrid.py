"""Reciprocal-rank fusion for chunk-level retrieval results."""

from __future__ import annotations

from collections.abc import Sequence


def rrf_fuse(
    rankings: Sequence[Sequence[int]],
    *,
    rrf_k: int = 60,
    limit: int | None = None,
) -> list[tuple[int, float]]:
    """Fuse ranked chunk positions, counting each chunk once per input ranking."""
    if rrf_k < 0:
        raise ValueError("rrf_k cannot be negative.")
    if limit is not None and limit <= 0:
        raise ValueError("limit must be positive when provided.")

    scores: dict[int, float] = {}
    for ranking in rankings:
        seen: set[int] = set()
        for rank, position in enumerate(ranking, start=1):
            if position in seen:
                continue
            seen.add(position)
            scores[position] = scores.get(position, 0.0) + 1.0 / (rrf_k + rank)

    fused = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return fused if limit is None else fused[:limit]
