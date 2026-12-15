"""Interactively review candidate conversations on the Windows host."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from legalrag.data.conversation_review import (
    TARGETS,
    decision_counts,
    file_sha256,
    load_progress,
    run_review,
)
from legalrag.data.conversation_validation import read_jsonl, validate_candidates


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path, default=ROOT / "data/processed/conversations_raw.jsonl"
    )
    parser.add_argument(
        "--progress", type=Path, default=ROOT / "results/conversation_review_progress.json"
    )
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/conversations.jsonl")
    args = parser.parse_args()
    for argument in ("input", "progress", "output"):
        value = getattr(args, argument)
        if not value.is_absolute():
            setattr(args, argument, ROOT / value)
    processed = ROOT / "data/processed"
    source_paths = {
        "dev_questions": processed / "questions_pool_in_small.jsonl",
        "test_questions": processed / "questions_test300.jsonl",
        "oos_questions": processed / "oos_questions.jsonl",
        "small_articles": ROOT / "data/small/articles.jsonl",
    }
    missing = [str(path) for path in [args.input, *source_paths.values()] if not path.is_file()]
    if missing:
        parser.error("Required dataset files are missing: " + ", ".join(missing))

    candidates = read_jsonl(args.input)
    report = validate_candidates(
        candidates,
        **{name: read_jsonl(path) for name, path in source_paths.items()},
    )
    global_issues = [issue for issue in report["issues"] if issue["conv_id"] == "<dataset>"]
    if global_issues:
        for issue in global_issues:
            print(f"DATASET INVALID: {issue['reason']}")
        return 1
    issue_map: dict[str, list[dict[str, str]]] = {}
    for issue in report["issues"]:
        issue_map.setdefault(issue["conv_id"], []).append(issue)

    state = load_progress(args.progress, file_sha256(args.input))
    state["input_path"] = str(args.input)
    outcome = run_review(
        candidates,
        issue_map,
        state,
        progress_path=args.progress,
        output_path=args.output,
    )
    print(f"review={outcome}; progress={args.progress}")
    if outcome == "exported":
        print(f"reviewed dataset={args.output}")
        return 0
    counts = decision_counts(state["decisions"], candidates)
    print(f"approved dev={counts['dev']}/{TARGETS['dev']} test={counts['test']}/{TARGETS['test']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
