"""Deterministic fixed and legal-structure-aware article chunking."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from legalrag.utils.text import approx_tokens

_WORD = re.compile(r"\S+")
_CLAUSE = re.compile(r"(?m)^\s*(\d+)\.\s+")
_POINT = re.compile(r"(?im)^\s*([a-zđ])\)\s+")
_TITLE_PREFIX = r"^\s*Điều\s+{}\s*[.．:]?\s*"


def _article_heading(article: Mapping[str, Any]) -> str:
    article_id = str(article["article_id"])
    title = str(article.get("title", "")).strip()
    title = re.sub(
        _TITLE_PREFIX.format(re.escape(article_id)), "", title, flags=re.IGNORECASE
    ).strip()
    heading = f"Điều {article_id}."
    return f"{heading} {title}" if title else heading


def _sentence_end(word: str) -> bool:
    candidate = word.rstrip("\"'”’)]}»")
    return candidate.endswith((".", "!", "?", ";", ":")) and not re.fullmatch(r"\d+\.", candidate)


def _fixed_segments(
    text: str,
    max_tokens: int,
    overlap_tokens: int,
    chars_per_token: float,
) -> list[str]:
    words = list(_WORD.finditer(text))
    if not words:
        return [text]

    max_chars = max(1, int(max_tokens * chars_per_token))
    overlap_chars = max(0, int(overlap_tokens * chars_per_token))
    segments: list[str] = []
    start_index = 0
    while start_index < len(words):
        preserve_boundaries = overlap_tokens == 0
        start = (
            (0 if start_index == 0 else words[start_index - 1].end())
            if preserve_boundaries
            else words[start_index].start()
        )
        limit = start + max_chars
        end_index = start_index
        while end_index + 1 < len(words) and words[end_index + 1].end() <= limit:
            end_index += 1
        if words[end_index].end() <= start:
            end_index = start_index

        sentence_ends = [
            index
            for index in range(start_index, end_index + 1)
            if _sentence_end(words[index].group())
        ]
        if sentence_ends:
            preferred = [
                index for index in sentence_ends if words[index].end() - start >= max_chars * 0.6
            ]
            if preferred:
                end_index = preferred[-1]

        end = (
            len(text)
            if preserve_boundaries and end_index == len(words) - 1
            else words[end_index].end()
        )
        segment = text[start:end] if preserve_boundaries else text[start:end].strip()
        if segment:
            segments.append(segment)
        if end_index == len(words) - 1:
            break
        next_start = max(start + 1, end - overlap_chars)
        next_index = next(
            (
                index
                for index in range(start_index + 1, len(words))
                if words[index].start() >= next_start
            ),
            end_index + 1,
        )
        start_index = max(start_index + 1, next_index)
    return segments


def _marked_segments(
    text: str, pattern: re.Pattern[str], group: int
) -> list[tuple[str, str | None]]:
    matches = list(pattern.finditer(text))
    if not matches:
        return [(text, None)]
    segments: list[tuple[str, str | None]] = []
    for index, match in enumerate(matches):
        start = 0 if index == 0 else match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        segments.append((text[start:end], match.group(group)))
    return segments


def _structure_units(
    text: str,
    max_tokens: int,
    chars_per_token: float,
) -> list[tuple[str, str | None]]:
    clauses = _marked_segments(text, _CLAUSE, 1)
    if len(clauses) == 1 and clauses[0][1] is None:
        return [
            (segment, None) for segment in _fixed_segments(text, max_tokens, 0, chars_per_token)
        ]

    units: list[tuple[str, str | None]] = []
    for clause_text, clause_id in clauses:
        if approx_tokens(clause_text, chars_per_token) <= max_tokens:
            units.append((clause_text, clause_id))
            continue
        points = _marked_segments(clause_text, _POINT, 1)
        for point_text, _ in points:
            if approx_tokens(point_text, chars_per_token) <= max_tokens:
                units.append((point_text, clause_id))
            else:
                units.extend(
                    (segment, clause_id)
                    for segment in _fixed_segments(point_text, max_tokens, 0, chars_per_token)
                )
    return units


def _group_structure_units(
    units: list[tuple[str, str | None]],
    max_tokens: int,
    min_tokens: int,
    chars_per_token: float,
) -> list[tuple[str, str | None]]:
    groups: list[tuple[str, str | None]] = []
    current_text = ""
    current_clauses: list[str] = []
    for text, clause in units:
        candidate = current_text + text
        if current_text and approx_tokens(candidate, chars_per_token) > max_tokens:
            groups.append(
                (current_text, current_clauses[0] if len(set(current_clauses)) == 1 else None)
            )
            current_text = ""
            current_clauses = []
        current_text += text
        if clause is not None:
            current_clauses.append(clause)
    if current_text:
        groups.append(
            (current_text, current_clauses[0] if len(set(current_clauses)) == 1 else None)
        )

    index = 0
    while index < len(groups) and len(groups) > 1:
        if approx_tokens(groups[index][0], chars_per_token) >= min_tokens:
            index += 1
            continue
        if index + 1 < len(groups):
            following = groups.pop(index + 1)
            current = groups[index]
            merged_clause = current[1] if current[1] == following[1] else None
            groups[index] = (current[0] + following[0], merged_clause)
        else:
            previous = groups.pop(index - 1)
            current = groups[index - 1]
            merged_clause = previous[1] if previous[1] == current[1] else None
            groups[index - 1] = (previous[0] + current[0], merged_clause)
            index -= 1
    return groups


def chunk_article(
    article: Mapping[str, Any],
    strategy: str,
    *,
    max_tokens: int = 512,
    overlap_tokens: int = 64,
    min_tokens: int = 128,
    chars_per_token: float = 3.348961821835231,
) -> list[dict[str, Any]]:
    """Chunk one article using `fixed` or `structure`, preserving source metadata."""
    if strategy not in {"fixed", "structure"}:
        raise ValueError(f"Unknown chunking strategy {strategy!r}; use fixed or structure.")
    if max_tokens <= 0 or min_tokens < 0 or overlap_tokens < 0:
        raise ValueError("Chunk limits must be positive and overlap/minimum cannot be negative.")
    if chars_per_token <= 0:
        raise ValueError("chars_per_token must be greater than zero.")

    text = str(article["text"])
    short_structure = strategy == "structure" and approx_tokens(text, chars_per_token) <= max_tokens
    if strategy == "fixed":
        pieces = [
            (piece, None)
            for piece in _fixed_segments(text, max_tokens, overlap_tokens, chars_per_token)
        ]
    elif short_structure:
        pieces = [(text, None)]
    else:
        units = _structure_units(text, max_tokens, chars_per_token)
        pieces = _group_structure_units(units, max_tokens, min_tokens, chars_per_token)

    parent_id = f"{article['law_id']}|{article['article_id']}"
    heading = _article_heading(article)
    chunks: list[dict[str, Any]] = []
    for chunk_number, (piece, clause) in enumerate(pieces):
        chunk_text = (
            piece
            if short_structure
            else f"{heading}\n{piece}"
            if strategy == "structure"
            else piece
        )
        chunks.append(
            {
                "chunk_id": f"{parent_id}|{chunk_number}",
                "law_id": article["law_id"],
                "law_key": article["law_key"],
                "article_id": article["article_id"],
                "clause": clause,
                "text": chunk_text,
                "parent_id": parent_id,
                "n_tokens": approx_tokens(chunk_text, chars_per_token),
                "title": article.get("title", ""),
            }
        )
    return chunks
