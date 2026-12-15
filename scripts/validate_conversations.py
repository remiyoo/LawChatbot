"""Audit the candidate conversation JSONL against prepared project data."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from legalrag.data.conversation_validation import read_jsonl, validate_candidates


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=ROOT / "data" / "processed" / "conversations_raw.jsonl",
    )
    args = parser.parse_args()
    if not args.input.is_absolute():
        args.input = ROOT / args.input
    processed = ROOT / "data" / "processed"
    paths = {
        "dev_questions": processed / "questions_pool_in_small.jsonl",
        "test_questions": processed / "questions_test300.jsonl",
        "oos_questions": processed / "oos_questions.jsonl",
        "small_articles": ROOT / "data" / "small" / "articles.jsonl",
    }
    missing = [str(path) for path in [args.input, *paths.values()] if not path.is_file()]
    if missing:
        parser.error("Required dataset files are missing: " + ", ".join(missing))

    report: dict[str, Any] = validate_candidates(
        read_jsonl(args.input),
        **{name: read_jsonl(path) for name, path in paths.items()},
    )
    report["input_path"] = str(args.input.relative_to(ROOT))
    report["input_sha256"] = _sha256(args.input)
    report["source_sha256"] = {name: _sha256(path) for name, path in paths.items()}
    output = ROOT / "results" / "t14_candidate_validation.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(output)

    print(
        f"candidates={report['candidate_count']} "
        f"dev={report['split_counts']['dev']} test={report['split_counts']['test']} "
        f"issues={report['issue_count']} valid={report['valid']}"
    )
    for issue in report["issues"]:
        print(f"{issue['conv_id']} turn={issue['turn']}: {issue['reason']}")
    print(f"report={output.relative_to(ROOT)}")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
