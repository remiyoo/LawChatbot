"""Create reproducible evaluation splits and held-out-law artifacts."""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from legalrag.data.subset import build_corpus_subsets
from legalrag.utils.io import read_jsonl, write_jsonl

OFF_TOPIC_QUESTIONS = (
    "Vì sao bầu trời ban ngày thường có màu xanh?",
    "Món phở bò thường được nấu với những loại gia vị nào?",
    "Làm thế nào để trồng húng quế trong chậu nhỏ?",
    "Hành tinh nào lớn nhất trong Hệ Mặt Trời?",
    "Tôi nên chuẩn bị gì cho chuyến đi bộ đường dài cuối tuần?",
    "Vì sao lá cây đổi màu vào mùa thu?",
    "Cách pha cà phê phin để có vị đậm hơn là gì?",
    "Những bài tập nào giúp người mới bắt đầu học bơi?",
    "Mèo nhà thường ngủ bao nhiêu giờ mỗi ngày?",
    "Tại sao một số loài chim di cư theo mùa?",
    "Làm sao để chụp ảnh bầu trời đêm bằng điện thoại?",
    "Có thể dùng nguyên liệu nào thay cho bơ khi làm bánh?",
    "Thành phố nào nổi tiếng với những chiếc thuyền gondola?",
    "Vì sao nước biển có vị mặn?",
    "Tôi nên chọn loại cây nào cho ban công ít ánh nắng?",
    "Cách phân biệt nấm kim châm và nấm đùi gà khi nấu ăn?",
    "Một chiếc xe đạp cần được bảo dưỡng những bộ phận nào?",
    "Nhạc cụ nào phù hợp để trẻ em bắt đầu học âm nhạc?",
    "Làm thế nào để sắp xếp hành lý gọn cho chuyến bay?",
    "Vì sao bánh mì thường nở phồng khi được nướng?",
    "Những vật dụng nào cần có khi bắt đầu vẽ màu nước?",
    "Cá voi xanh có thể dài khoảng bao nhiêu mét?",
    "Làm sao để giữ rau xanh tươi lâu trong tủ lạnh?",
    "Có những cách nào để giảm tiếng ồn trong phòng làm việc?",
    "Mặt trăng mất bao lâu để quay quanh Trái Đất?",
    "Tôi nên tưới cây xương rồng với tần suất như thế nào?",
    "Các màu cơ bản trong hội họa truyền thống là những màu nào?",
    "Vì sao bột bánh cần được để nghỉ trước khi nướng?",
    "Địa điểm nào thích hợp để ngắm san hô ở vùng biển nhiệt đới?",
    "Làm thế nào để tạo thói quen đọc sách mỗi ngày?",
)


@dataclass(frozen=True)
class SplitConfig:
    """Validated parameters for the Day 2 split and corpus generation."""

    seed: int
    expected_official_test_count: int
    test_size: int
    dev_size: int
    n_heldout_laws: int
    heldout_min_questions: int
    heldout_max_articles: int
    small_noise_law_fraction: float
    tiny_article_count: int
    tiny_question_count: int
    off_topic_count: int

    def validate(self) -> None:
        if (
            min(
                self.test_size,
                self.expected_official_test_count,
                self.dev_size,
                self.n_heldout_laws,
                self.heldout_min_questions,
                self.heldout_max_articles,
                self.tiny_article_count,
                self.tiny_question_count,
                self.off_topic_count,
            )
            <= 0
        ):
            raise ValueError("Split sizes and held-out constraints must be positive.")
        if not 0.2 <= self.small_noise_law_fraction <= 0.3:
            raise ValueError("Small-corpus noise fraction must be between 0.2 and 0.3.")
        if self.off_topic_count != len(OFF_TOPIC_QUESTIONS):
            raise ValueError(
                f"Exactly {len(OFF_TOPIC_QUESTIONS)} off-topic candidates are defined."
            )


def _gold_laws(question: dict[str, Any]) -> set[str]:
    return {str(label["law_key"]) for label in question["gold"]}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_questions(path: Path, questions: list[dict[str, Any]], name: str) -> None:
    records = []
    for question in questions:
        record = dict(question)
        record["split"] = name
        records.append(record)
    write_jsonl(path, sorted(records, key=lambda question: question["qid"]))


def create_splits(
    data_root: str | Path,
    results_root: str | Path,
    config: SplitConfig,
) -> dict[str, Any]:
    """Write test300/dev/pool/OOS and tiny/small, including measured sizes and hashes."""
    config.validate()
    root = Path(data_root)
    processed = root / "processed"
    articles = list(read_jsonl(processed / "articles.jsonl"))
    questions = list(read_jsonl(processed / "questions.jsonl"))
    article_counts = Counter(str(article["law_key"]) for article in articles)
    test_questions = [question for question in questions if question["official_split"] == "test"]
    train_questions = [question for question in questions if question["official_split"] == "train"]
    if len(test_questions) != config.expected_official_test_count:
        raise ValueError(
            f"Expected {config.expected_official_test_count} official test questions; "
            f"found {len(test_questions)}."
        )

    test_laws = set().union(*(_gold_laws(question) for question in test_questions))
    train_law_questions = Counter(
        law_key for question in train_questions for law_key in _gold_laws(question)
    )
    candidates = sorted(
        law_key
        for law_key, count in train_law_questions.items()
        if law_key not in test_laws
        and count >= config.heldout_min_questions
        and article_counts[law_key] <= config.heldout_max_articles
    )
    if len(candidates) < config.n_heldout_laws:
        raise ValueError(
            f"Only {len(candidates)} laws qualify for held-out; "
            f"{config.n_heldout_laws} are required."
        )
    random.Random(config.seed).shuffle(candidates)
    heldout_law_keys = set(candidates[: config.n_heldout_laws])

    heldout_questions: list[dict[str, Any]] = []
    mixed_heldout_questions: list[dict[str, Any]] = []
    remaining_train: list[dict[str, Any]] = []
    for question in train_questions:
        gold_laws = _gold_laws(question)
        overlap = gold_laws & heldout_law_keys
        if overlap and not (gold_laws - heldout_law_keys):
            heldout_questions.append(question)
        elif overlap:
            mixed_heldout_questions.append(question)
        else:
            remaining_train.append(question)

    for question in test_questions:
        if _gold_laws(question) & heldout_law_keys:
            raise ValueError("A selected held-out law occurs in the official test questions.")
    if len(remaining_train) < config.dev_size:
        raise ValueError(
            f"Only {len(remaining_train)} train questions remain for dev size {config.dev_size}."
        )

    rng = random.Random(config.seed)
    test_sample = rng.sample(sorted(test_questions, key=lambda q: q["qid"]), config.test_size)
    dev_sample = rng.sample(sorted(remaining_train, key=lambda q: q["qid"]), config.dev_size)
    dev_ids = {question["qid"] for question in dev_sample}
    pool = [question for question in remaining_train if question["qid"] not in dev_ids]
    test_ids = {question["qid"] for question in test_sample}
    tiny_candidates = [
        question
        for question in test_questions
        if question["qid"] not in test_ids and not (_gold_laws(question) & heldout_law_keys)
    ]
    if len(tiny_candidates) < config.tiny_question_count:
        raise ValueError(
            f"Only {len(tiny_candidates)} official test questions remain for the tiny set."
        )
    tiny_sample = rng.sample(
        sorted(tiny_candidates, key=lambda q: q["qid"]), config.tiny_question_count
    )

    partitions = {
        "test300": test_sample,
        "dev": dev_sample,
        "pool": pool,
    }
    all_partition_ids: set[str] = set()
    for name, partition in partitions.items():
        ids = {str(question["qid"]) for question in partition}
        if len(ids) != len(partition) or all_partition_ids & ids:
            raise ValueError(f"Question ids overlap or duplicate in partition '{name}'.")
        all_partition_ids.update(ids)
    heldout_ids = {str(question["qid"]) for question in heldout_questions}
    if len(heldout_ids) != len(heldout_questions) or all_partition_ids & heldout_ids:
        raise ValueError("Held-out question ids overlap another evaluation partition.")

    for name, partition in (("test300", test_sample), ("dev", dev_sample), ("pool", pool)):
        _write_questions(processed / f"questions_{name}.jsonl", partition, name)
    oos = [
        {
            "qid": str(question["qid"]),
            "text": str(question["text"]),
            "kind": "held_out_law",
        }
        for question in heldout_questions
    ]
    oos.extend(
        {
            "qid": f"off_topic_{index:03d}",
            "text": text,
            "kind": "off_topic",
        }
        for index, text in enumerate(OFF_TOPIC_QUESTIONS, start=1)
    )
    oos_ids = [record["qid"] for record in oos]
    if len(oos_ids) != len(set(oos_ids)) or set(oos_ids) & all_partition_ids:
        raise ValueError("OOS question ids overlap another evaluation partition.")
    write_jsonl(processed / "oos_questions.jsonl", sorted(oos, key=lambda row: row["qid"]))

    subset_metrics = build_corpus_subsets(
        articles=articles,
        test_questions=test_sample,
        dev_questions=dev_sample,
        tiny_questions=tiny_sample,
        heldout_law_keys=heldout_law_keys,
        output_root=root,
        seed=config.seed,
        tiny_article_count=config.tiny_article_count,
        small_noise_law_fraction=config.small_noise_law_fraction,
    )
    heldout_laws = [
        {
            "law_key": law_key,
            "article_count": article_counts[law_key],
            "train_question_count": train_law_questions[law_key],
            "alias_ids": sorted(
                alias_id
                for article in articles
                if article["law_key"] == law_key
                for alias_id in article.get("alias_ids", [])
            ),
        }
        for law_key in sorted(heldout_law_keys)
    ]

    output_paths = {
        "test300": processed / "questions_test300.jsonl",
        "dev": processed / "questions_dev.jsonl",
        "pool": processed / "questions_pool.jsonl",
        "oos": processed / "oos_questions.jsonl",
        "tiny_articles": root / "tiny" / "articles.jsonl",
        "tiny_questions": root / "tiny" / "questions.jsonl",
        "small_articles": root / "small" / "articles.jsonl",
    }
    result: dict[str, Any] = {
        "seed": config.seed,
        "official_test_question_count": len(test_questions),
        "selected_law_details": heldout_laws,
        "split_counts": {
            "test300": len(test_sample),
            "dev": len(dev_sample),
            "pool": len(pool),
            "held_out_law_questions": len(heldout_questions),
            "mixed_heldout_dropped": len(mixed_heldout_questions),
            "off_topic": len(OFF_TOPIC_QUESTIONS),
            "oos_total": len(oos),
        },
        "tiny_question_ids": sorted(question["qid"] for question in tiny_sample),
        **subset_metrics,
        "heldout_law_count": len(heldout_law_keys),
        "heldout_laws": sorted(heldout_law_keys),
        "hashes": {
            "input_articles": _sha256(processed / "articles.jsonl"),
            "input_questions": _sha256(processed / "questions.jsonl"),
            **{name: _sha256(path) for name, path in output_paths.items()},
        },
        "parameters": asdict(config),
    }
    result_root = Path(results_root)
    result_root.mkdir(parents=True, exist_ok=True)
    (result_root / "splits.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (processed / "splits.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return result
