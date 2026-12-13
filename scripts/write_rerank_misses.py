"""Write a diagnostic list of E3 reranked queries with no relevant top-10 result."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeAlias

ROOT = Path(__file__).resolve().parents[1]
ArticleKey: TypeAlias = tuple[str, str]


def _markdown_cell(value: object) -> str:
    return str(value).replace("|", r"\|").replace("\r", " ").replace("\n", " ")


def write_misses(
    results_root: str | Path = ROOT / "results",
    data_root: str | Path = ROOT / "data",
) -> Path:
    results_path = Path(results_root)
    data_path = Path(data_root)
    run_dir = results_path / "runs" / "e03_rerank_on"
    predictions_path = run_dir / "predictions.jsonl"
    questions_path = data_path / "processed" / "questions_dev.jsonl"
    articles_path = data_path / "small" / "articles.jsonl"
    equivalents_path = data_path / "processed" / "equivalent_keys.json"
    for path in (predictions_path, questions_path, articles_path, equivalents_path):
        if not path.is_file():
            raise FileNotFoundError(f"Required rerank-miss input is missing: {path}")

    predictions = [
        json.loads(line)
        for line in predictions_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    questions = {
        str(row["qid"]): row
        for row in (
            json.loads(line)
            for line in questions_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    articles = {
        (str(row["law_key"]), str(row["article_id"])): row
        for row in (
            json.loads(line)
            for line in articles_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    equivalence_map: dict[ArticleKey, set[ArticleKey]] = {}
    for raw_group in json.loads(equivalents_path.read_text(encoding="utf-8")):
        group = {(str(law_key), str(article_id)) for law_key, article_id in raw_group}
        for key in group:
            equivalence_map[key] = group

    misses: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for prediction in predictions:
        question = questions.get(str(prediction["qid"]))
        if question is None:
            raise ValueError(f"Prediction has no dev question: {prediction['qid']}")
        gold = {(str(label["law_key"]), str(label["article_id"])) for label in question["gold"]}
        retrieved = {
            (str(item["law_key"]), str(item["article_id"])) for item in prediction["retrieved"][:10]
        }
        relevant = set().union(*(equivalence_map.get(key, {key}) | {key} for key in gold))
        if retrieved.isdisjoint(relevant):
            misses.append((prediction, question))

    lines = [
        "# E3 rerank-on: dev queries with no relevant top-10 result",
        "",
        "Derived from the saved `predictions.jsonl`; no retrieval or reranking was run.",
        (
            "A query is listed when none of its gold articles or equivalent duplicate/alias articles "
            "appears in the returned top 10."
        ),
        (
            "The duplicate/alias flag is `yes` when any gold article has `alias_ids` or belongs to "
            "an equivalence group containing multiple article keys."
        ),
        "",
        f"- Misses: {len(misses)} / {len(predictions)}",
        "- `multi_label`: more than one gold article.",
        "- Top-3 scores are the saved reranker scores.",
        "",
    ]
    for index, (prediction, question) in enumerate(misses, start=1):
        gold_labels: list[str] = []
        has_alias_or_duplicate = False
        for label in question["gold"]:
            key = str(label["law_key"]), str(label["article_id"])
            article = articles.get(key)
            if article is None:
                raise ValueError(f"Gold article is absent from small corpus: {key!r}")
            gold_labels.append(
                f"{str(article['law_id']).upper()}, Điều {article['article_id']}, "
                f"{article['title']}"
            )
            has_alias_or_duplicate |= bool(article.get("alias_ids")) or (
                len(equivalence_map.get(key, {key})) > 1
            )

        top_three = prediction["retrieved"][:3]
        returned = (
            "; ".join(
                f"{str(item['law_id']).upper()}, Điều {item['article_id']}, "
                f"score={float(item['score']):.6f}"
                for item in top_three
            )
            or "(không có)"
        )
        lines.extend(
            [
                f"## {index}. {prediction['qid']}",
                "",
                f"- Câu hỏi: {_markdown_cell(question['text'])}",
                f"- Nhãn: {_markdown_cell('; '.join(gold_labels))}",
                f"- Top-3: {_markdown_cell(returned)}",
                f"- `has_penalty_word`: {str(bool(question['has_penalty_word'])).lower()}",
                f"- Nhiều nhãn: {str(len(question['gold']) > 1).lower()}",
                f"- Trùng nội dung/alias: {str(has_alias_or_duplicate).lower()}",
                "",
            ]
        )

    output_path = run_dir / "misses.md"
    output_path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return output_path


if __name__ == "__main__":
    print(write_misses())
