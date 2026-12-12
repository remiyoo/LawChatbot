"""Chunking tests for fixed windows and legal article structure."""

from legalrag.data.chunking import chunk_article


def _article(text: str) -> dict:
    return {
        "law_id": "01/2020/nd-cp",
        "law_key": "01/2020/nd-cp",
        "article_id": "8",
        "title": "Điều 8. Tiêu đề kiểm thử",
        "text": text,
    }


def _body(chunk: dict) -> str:
    heading = "Điều 8. Tiêu đề kiểm thử\n"
    return chunk["text"].removeprefix(heading)


def test_short_structured_article_is_preserved_exactly() -> None:
    text = "1. Nội dung ngắn.\n2. Nội dung tiếp theo."

    chunks = chunk_article(_article(text), "structure", max_tokens=512)

    assert len(chunks) == 1
    assert chunks[0]["text"] == text
    assert chunks[0]["parent_id"] == "01/2020/nd-cp|8"


def test_empty_article_still_has_one_chunk() -> None:
    chunks = chunk_article(_article(""), "fixed")

    assert len(chunks) == 1
    assert chunks[0]["text"] == ""
    assert chunks[0]["n_tokens"] == 0


def test_long_structure_chunks_repeat_heading_and_reconstruct_source() -> None:
    text = (
        "1. Khoản một có nội dung dài để kiểm tra việc tách theo ranh giới khoản "
        "và giữ nguyên thứ tự của toàn bộ văn bản.\n"
        "2. Khoản hai gồm các điểm cần được phân chia riêng khi vượt giới hạn.\n"
        "a) Điểm a có một câu giải thích đủ dài để tạo thành một phần văn bản riêng.\n"
        "b) Điểm b tiếp tục nội dung với nhiều từ để bảo đảm chia đúng ranh giới.\n"
        "3. Khoản ba kết thúc điều luật bằng một nội dung hoàn chỉnh."
    )

    chunks = chunk_article(
        _article(text),
        "structure",
        max_tokens=28,
        min_tokens=10,
        chars_per_token=2,
    )

    assert len(chunks) > 1
    assert all(chunk["text"].startswith("Điều 8. Tiêu đề kiểm thử\n") for chunk in chunks)
    assert "".join(_body(chunk) for chunk in chunks) == text
    assert len({chunk["chunk_id"] for chunk in chunks}) == len(chunks)
    assert all(chunk["parent_id"] == "01/2020/nd-cp|8" for chunk in chunks)
    assert [chunk["chunk_id"] for chunk in chunks] == [
        f"01/2020/nd-cp|8|{index}" for index in range(len(chunks))
    ]


def test_long_article_keeps_heading_if_minimum_merge_leaves_one_chunk() -> None:
    text = (
        "1. Khoản một có nội dung dài hơn giới hạn tối đa được cấu hình.\n"
        "2. Khoản hai tiếp tục nội dung với đủ số từ để bị chia thành nhiều phần."
    )

    chunks = chunk_article(
        _article(text),
        "structure",
        max_tokens=10,
        min_tokens=1000,
        chars_per_token=2,
    )

    assert len(chunks) == 1
    assert chunks[0]["text"].startswith("Điều 8. Tiêu đề kiểm thử\n")
    assert _body(chunks[0]) == text


def test_fixed_strategy_is_repeatable_and_overlaps_adjacent_windows() -> None:
    text = " ".join(f"Câu mẫu số {index} kết thúc." for index in range(1, 25))
    article = _article(text)

    first = chunk_article(
        article,
        "fixed",
        max_tokens=24,
        overlap_tokens=6,
        chars_per_token=2,
    )
    second = chunk_article(
        article,
        "fixed",
        max_tokens=24,
        overlap_tokens=6,
        chars_per_token=2,
    )

    assert first == second
    assert len(first) > 1
    for index in range(len(first) - 1):
        previous = first[index]["text"].split()
        following = first[index + 1]["text"].split()
        overlap = max(
            (
                size
                for size in range(1, min(len(previous), len(following)) + 1)
                if previous[-size:] == following[:size]
            ),
            default=0,
        )
        assert 1 <= overlap <= 5


def test_unknown_strategy_is_rejected() -> None:
    import pytest

    with pytest.raises(ValueError, match="use fixed or structure"):
        chunk_article(_article("Text"), "recursive")
