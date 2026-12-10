"""Text normalization and token-count helpers."""

from __future__ import annotations

import math
import unicodedata


def normalize(text: str) -> str:
    """Normalize Unicode and collapse all whitespace runs."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def word_tokenize(text: str) -> list[str]:
    """Tokenize Vietnamese text with pyvi, importing it only when requested."""
    try:
        from pyvi import ViTokenizer
    except ImportError as exc:
        raise RuntimeError("Vietnamese tokenization requires the 'pyvi' package.") from exc
    normalized = normalize(text)
    return ViTokenizer.tokenize(normalized).split() if normalized else []


def approx_tokens(text: str, chars_per_token: float) -> int:
    """Estimate token count using a configured character-to-token ratio."""
    if chars_per_token <= 0:
        raise ValueError("chars_per_token must be greater than zero.")
    return math.ceil(len(text) / chars_per_token)
