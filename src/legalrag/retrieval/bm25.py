"""BM25 tokenization and index helpers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import bm25s

from legalrag.utils.text import word_tokenize

_PUNCTUATION = re.compile(r"[^\w]+", flags=re.UNICODE)


def tokenize(text: str) -> list[str]:
    """Apply the shared Vietnamese tokenizer and remove punctuation."""
    return [
        token for item in word_tokenize(text.casefold()) if (token := _PUNCTUATION.sub("", item))
    ]


def build_index(chunks: list[dict[str, Any]], output_dir: str | Path) -> None:
    """Build and persist a BM25S index over chunk text."""
    index = bm25s.BM25()
    index.index([tokenize(str(chunk["text"])) for chunk in chunks], show_progress=False)
    index.save(str(output_dir), show_progress=False)


def load_index(index_dir: str | Path) -> bm25s.BM25:
    """Load a persisted BM25S index."""
    return bm25s.BM25.load(
        str(index_dir),
        load_corpus=False,
        show_progress=False,
        verbosity=0,
    )


def search(index: bm25s.BM25, query: str, k: int) -> tuple[list[int], list[float]]:
    """Return chunk positions and scores for one query."""
    query_tokens = tokenize(query)
    if not query_tokens or k <= 0:
        return [], []
    positions, scores = index.retrieve(
        [query_tokens],
        k=k,
        show_progress=False,
    )
    return positions[0].tolist(), scores[0].tolist()
