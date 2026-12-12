"""Tests for deterministic held-out splits and corpus subsets."""

import json
from pathlib import Path

from legalrag.data.split import SplitConfig, create_splits
from legalrag.utils.io import write_jsonl


def _question(qid: str, split: str, law_keys: list[str]) -> dict:
    return {
        "qid": qid,
        "text": f"question {qid}",
        "gold": [{"law_key": law_key, "article_id": "1"} for law_key in law_keys],
        "split": split,
        "official_split": split,
        "has_penalty_word": False,
    }


def _article(law_key: str, alias_ids: list[str] | None = None) -> dict:
    return {
        "law_id": law_key,
        "law_key": law_key,
        "article_id": "1",
        "title": f"Article {law_key}",
        "text": f"Text {law_key}",
        "law_type": "TEST",
        "law_year": 2020,
        "alias_ids": alias_ids or [],
    }


def _fixture(tmp_path: Path) -> tuple[Path, Path, SplitConfig]:
    data_root = tmp_path / "data"
    processed = data_root / "processed"
    processed.mkdir(parents=True)
    laws = [f"law-{index:02d}" for index in range(10)]
    articles = [_article(law) for law in laws]
    articles[0]["alias_ids"] = ["heldout-alias+1"]
    articles.append(_article("heldout-alias"))
    questions = [
        *[_question(f"heldout-{index}", "train", [laws[0]]) for index in range(3)],
        *[_question(f"train-{index}", "train", [laws[index + 1]]) for index in range(6)],
        *[_question(f"test-{index}", "test", [laws[index + 4]]) for index in range(4)],
    ]
    write_jsonl(processed / "articles.jsonl", articles)
    write_jsonl(processed / "questions.jsonl", questions)
    return (
        data_root,
        tmp_path / "results",
        SplitConfig(
            seed=42,
            expected_official_test_count=4,
            test_size=2,
            dev_size=2,
            n_heldout_laws=1,
            heldout_min_questions=3,
            heldout_max_articles=10,
            small_noise_law_fraction=0.25,
            tiny_article_count=5,
            tiny_question_count=1,
            off_topic_count=30,
        ),
    )


def test_splits_are_deterministic_disjoint_and_exclude_heldout_aliases(tmp_path: Path) -> None:
    data_root, results_root, config = _fixture(tmp_path)
    first = create_splits(data_root, results_root, config)
    first_bytes = (results_root / "splits.json").read_bytes()

    second = create_splits(data_root, results_root, config)
    assert (results_root / "splits.json").read_bytes() == first_bytes
    data_manifest = data_root / "processed" / "splits.json"
    assert data_manifest.read_bytes() == first_bytes
    assert first == second
    assert first["heldout_law_count"] == 1
    assert len(first["heldout_laws"]) == 1
    assert first["split_counts"]["held_out_law_questions"] == 3

    processed = data_root / "processed"
    dev = [json.loads(row) for row in (processed / "questions_dev.jsonl").read_text().splitlines()]
    test = [
        json.loads(row) for row in (processed / "questions_test300.jsonl").read_text().splitlines()
    ]
    pool = [
        json.loads(row) for row in (processed / "questions_pool.jsonl").read_text().splitlines()
    ]
    oos = [json.loads(row) for row in (processed / "oos_questions.jsonl").read_text().splitlines()]
    ids = [{question["qid"] for question in part} for part in (dev, test, pool, oos)]
    assert all(not left & right for index, left in enumerate(ids) for right in ids[index + 1 :])
    assert sum(row["kind"] == "off_topic" for row in oos) == 30

    for corpus in ("tiny", "small"):
        subset = [
            json.loads(row)
            for row in (data_root / corpus / "articles.jsonl").read_text().splitlines()
        ]
        assert all(article["law_key"] != "law-00" for article in subset)
        assert all(article["law_key"] != "heldout-alias" for article in subset)


def test_small_contains_dev_test_laws_and_records_measured_minimum(tmp_path: Path) -> None:
    data_root, results_root, config = _fixture(tmp_path)
    result = create_splits(data_root, results_root, config)
    small = [
        json.loads(row) for row in (data_root / "small" / "articles.jsonl").read_text().splitlines()
    ]
    small_laws = {article["law_key"] for article in small}

    assert result["small_minimum_article_count"] == result["small_minimum_law_count"]
    assert result["small_article_count"] == len(small)
    assert result["small_minimum_law_count"] < result["small_law_count"]
    assert (
        result["small_noise_law_count"]
        == result["small_law_count"] - result["small_minimum_law_count"]
    )
    assert all(
        label["law_key"] in small_laws
        for path in (
            data_root / "processed" / "questions_dev.jsonl",
            data_root / "processed" / "questions_test300.jsonl",
        )
        for row in path.read_text().splitlines()
        for label in json.loads(row)["gold"]
    )
