"""Persistent, human-driven review state for candidate conversations."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from legalrag.data.conversations import _passes_followup

TARGETS = {"dev": 6, "test": 14}
STATE_VERSION = 1


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_progress(path: Path, input_sha256: str) -> dict[str, Any]:
    if not path.is_file():
        return {
            "version": STATE_VERSION,
            "input_sha256": input_sha256,
            "cursor": 0,
            "decisions": {},
        }
    state = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(state, dict) or state.get("version") != STATE_VERSION:
        raise ValueError(f"Unsupported review state in {path}.")
    if state.get("input_sha256") != input_sha256:
        raise ValueError(
            "Candidate dataset changed since this review state was saved; "
            "preserve the state and start a separate review."
        )
    if not isinstance(state.get("decisions"), dict):
        raise TypeError(f"Invalid decisions object in {path}.")
    if not isinstance(state.get("cursor"), int):
        raise TypeError(f"Invalid review cursor in {path}.")
    return state


def save_progress(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def decision_counts(decisions: dict[str, Any], candidates: list[dict[str, Any]]) -> dict[str, int]:
    splits = {str(item.get("conv_id")): str(item.get("split")) for item in candidates}
    return {
        split: sum(
            decision.get("status") == "accepted" and splits.get(conv_id) == split
            for conv_id, decision in decisions.items()
            if isinstance(decision, dict)
        )
        for split in TARGETS
    }


def export_if_complete(
    candidates: list[dict[str, Any]],
    state: dict[str, Any],
    output_path: Path,
) -> bool:
    if decision_counts(state["decisions"], candidates) != TARGETS:
        return False
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite reviewed dataset: {output_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as file:
        for candidate in candidates:
            conv_id = str(candidate["conv_id"])
            decision = state["decisions"].get(conv_id, {})
            if decision.get("status") != "accepted":
                continue
            record = json.loads(json.dumps(candidate, ensure_ascii=False))
            edited = decision.get("edited_follow_up")
            if isinstance(edited, str):
                record["turns"][1]["user"] = edited
            record["provenance"]["review_status"] = "accepted_by_human"
            record["human_review"] = {
                "status": "accepted",
                "reviewed_at": decision["reviewed_at"],
            }
            if decision.get("edit_reason"):
                record["human_review"]["edit_reason"] = decision["edit_reason"]
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
    temporary.replace(output_path)
    return True


def _effective_issues(
    issues: list[dict[str, str]], candidate: dict[str, Any], edited_follow_up: str | None
) -> list[dict[str, str]]:
    if edited_follow_up is None:
        return issues
    turns = candidate.get("turns", [])
    if len(turns) != 4:
        return issues
    if not _passes_followup(
        edited_follow_up,
        str(turns[0].get("user", "")),
        str(turns[1].get("gold_standalone", "")),
    ):
        return issues
    return [
        issue
        for issue in issues
        if not (
            issue["turn"] == "follow_up"
            and issue["reason"]
            in {
                "Follow-up fails the automatic filter.",
                "Duplicate follow-up text in candidate dataset.",
            }
        )
    ]


def _display(candidate: dict[str, Any], edited_follow_up: str | None) -> None:
    print(f"\n{candidate.get('conv_id')} | split={candidate.get('split')}")
    for index, turn in enumerate(candidate.get("turns", []), start=1):
        if not isinstance(turn, dict):
            print(f"turn {index}: <invalid>")
            continue
        user = edited_follow_up if index == 2 and edited_follow_up is not None else turn.get("user")
        print(f"turn {index} [{turn.get('turn_type')}]: {user}")
        if index == 1:
            print(f"  standalone: {turn.get('gold_standalone')}")
        print(f"  gold_articles: {json.dumps(turn.get('gold_articles'), ensure_ascii=False)}")
    print("provenance:")
    print(json.dumps(candidate.get("provenance"), ensure_ascii=False, indent=2))


def run_review(
    candidates: list[dict[str, Any]],
    issue_map: dict[str, list[dict[str, str]]],
    state: dict[str, Any],
    *,
    progress_path: Path,
    output_path: Path,
    input_fn: Callable[[str], str] = input,
) -> str:
    if not candidates:
        raise ValueError("No candidate conversations to review.")
    start = int(state.get("cursor", 0)) % len(candidates)
    for offset in range(len(candidates)):
        index = (start + offset) % len(candidates)
        candidate = candidates[index]
        conv_id = str(candidate.get("conv_id"))
        decision = state["decisions"].get(conv_id, {})
        if decision.get("status") in {"accepted", "rejected"}:
            continue

        counts = decision_counts(state["decisions"], candidates)
        if counts == TARGETS:
            save_progress(progress_path, state)
            export_if_complete(candidates, state, output_path)
            return "exported"
        edited = decision.get("edited_follow_up")
        _display(candidate, edited if isinstance(edited, str) else None)
        split = str(candidate.get("split"))
        print(
            f"progress dev {counts['dev']}/{TARGETS['dev']} | "
            f"test {counts['test']}/{TARGETS['test']}"
        )
        errors = _effective_issues(
            issue_map.get(conv_id, []),
            candidate,
            edited if isinstance(edited, str) else None,
        )
        for issue in errors:
            print(f"INVALID {issue['turn']}: {issue['reason']}")

        while True:
            command = input_fn("[a]ccept [e]dit follow-up [d]iscard [s]kip [q]uit: ")
            command = command.strip().lower()
            if command == "q":
                state["cursor"] = index
                save_progress(progress_path, state)
                return "paused"
            if command == "s":
                state["cursor"] = (index + 1) % len(candidates)
                save_progress(progress_path, state)
                break
            if command == "e":
                if errors and any(issue["turn"] != "follow_up" for issue in errors):
                    print("Cannot edit around invalid source, split, or gold metadata.")
                    continue
                new_text = input_fn("Edited follow-up (empty cancels): ").strip()
                if not new_text:
                    continue
                previous = str(candidate["turns"][0]["user"])
                current = str(candidate["turns"][1]["gold_standalone"])
                if not _passes_followup(new_text, previous, current):
                    print("Edited follow-up fails the automatic filter; no change saved.")
                    continue
                reason = input_fn("Reason for edit: ").strip()
                if not reason:
                    print("An edit reason is required.")
                    continue
                decision["edited_follow_up"] = new_text
                decision["edit_reason"] = reason
                decision["edit_recorded_at"] = datetime.now(UTC).isoformat()
                state["decisions"][conv_id] = decision
                save_progress(progress_path, state)
                edited = new_text
                _display(candidate, edited)
                errors = _effective_issues(issue_map.get(conv_id, []), candidate, edited)
                for issue in errors:
                    print(f"INVALID {issue['turn']}: {issue['reason']}")
                continue
            if command == "d":
                reason = input_fn("Reason for discard: ").strip()
                if not reason:
                    print("A discard reason is required.")
                    continue
                state["decisions"][conv_id] = {
                    "status": "rejected",
                    "reason": reason,
                    "reviewed_at": datetime.now(UTC).isoformat(),
                    "edited_follow_up": decision.get("edited_follow_up"),
                    "edit_reason": decision.get("edit_reason"),
                }
                state["cursor"] = (index + 1) % len(candidates)
                save_progress(progress_path, state)
                break
            if command == "a":
                if errors:
                    print("Invalid candidates cannot be accepted; discard or skip them.")
                    continue
                if counts[split] >= TARGETS[split]:
                    print(f"The {split} acceptance target is already reached.")
                    continue
                state["decisions"][conv_id] = {
                    **decision,
                    "status": "accepted",
                    "reviewed_at": datetime.now(UTC).isoformat(),
                }
                state["cursor"] = (index + 1) % len(candidates)
                save_progress(progress_path, state)
                if decision_counts(state["decisions"], candidates) == TARGETS:
                    export_if_complete(candidates, state, output_path)
                    return "exported"
                break
            print("Unknown choice; enter a, e, d, s, or q.")

    state["cursor"] = start
    save_progress(progress_path, state)
    return "incomplete"
