"""Validation and deduplication of numbered answer citations."""

from __future__ import annotations

import re
from dataclasses import dataclass

_CITATION_PATTERN = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True)
class CitationExtraction:
    citations: list[int]
    invalid_citations: list[int]


def extract_citations(text: str, source_count: int) -> CitationExtraction:
    """Return unique valid source numbers and unique invalid numbers in appearance order."""
    if source_count < 0:
        raise ValueError("source_count must not be negative.")
    valid: list[int] = []
    invalid: list[int] = []
    for match in _CITATION_PATTERN.finditer(text):
        number = int(match.group(1))
        target = valid if 1 <= number <= source_count else invalid
        if number not in target:
            target.append(number)
    return CitationExtraction(valid, invalid)
