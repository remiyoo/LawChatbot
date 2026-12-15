"""Repartition saved OOS data, recalibrate saved scores, and filter pool to small."""

from __future__ import annotations

import hashlib
import json
import os
import random
import sys
import tempfile
from collections import Counter
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from legalrag.generation.calibration import calibration_fingerprint

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
RESULTS = ROOT / "results"
SEED = 42
T09_COMMIT = "690f9de"
T09_OOS_SHA256 = "3d9b605ece2c4398d2387606eb09b87e2baf2364567896dc2f848d5b5fda07a6"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
        newline="\n",
    )


def sha256_jsonl(rows: list[dict[str, Any]]) -> str:
    content = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _saved_prediction_fingerprint(
    predictions: list[dict[str, Any]],
    dev_questions: list[dict[str, Any]],
    oos_questions: list[dict[str, Any]],
    retrieval_settings: dict[str, Any],
    manifest: dict[str, Any],
    *,
    dev_sha256: str,
    oos_sha256: str,
) -> tuple[str, str]:
    expected: dict[tuple[str, str], tuple[str, bool]] = {}
    for row in dev_questions:
        key = ("dev", str(row["qid"]))
        if key in expected:
            raise ValueError(f"Duplicate dev qid in calibration input: {key[1]}")
        expected[key] = ("answerable", True)
    for row in oos_questions:
        key = ("oos", str(row["qid"]))
        if key in expected:
            raise ValueError(f"Duplicate OOS qid in calibration input: {key[1]}")
        expected[key] = (str(row["kind"]), False)

    prediction_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for row in predictions:
        key = (str(row.get("split")), str(row.get("qid")))
        if key in prediction_by_key:
            raise ValueError(f"Duplicate saved calibration prediction: {key!r}")
        prediction_by_key[key] = row
    if prediction_by_key.keys() != expected.keys():
        raise ValueError("Saved calibration prediction qids do not exactly match dev and OOS.")
    for key, (kind, answerable) in expected.items():
        prediction = prediction_by_key[key]
        if prediction.get("kind") != kind or prediction.get("answerable") is not answerable:
            raise ValueError(f"Saved calibration label does not match input qid: {key!r}")

    source_fingerprints = {row.get("config_sha256") for row in predictions}
    if len(source_fingerprints) != 1 or not all(
        isinstance(value, str) and value for value in source_fingerprints
    ):
        raise ValueError("Saved predictions do not have one consistent source fingerprint.")
    source_fingerprint = str(next(iter(source_fingerprints)))

    if retrieval_settings.get("rerank_candidate_mode") != "chunk_top10":
        raise ValueError("Only the reviewed chunk_top10 metadata addition is allowed.")
    historical_settings = deepcopy(retrieval_settings)
    historical_settings.pop("rerank_candidate_mode")
    expected_source_fingerprint = calibration_fingerprint(
        historical_settings,
        manifest,
        dev_sha256=dev_sha256,
        oos_sha256=T09_OOS_SHA256,
        rerank_top_n=int(retrieval_settings["reranker"]["top_n"]),
    )
    if source_fingerprint != expected_source_fingerprint:
        raise ValueError(
            "Saved prediction provenance does not match T09 with only the reviewed "
            "OOS split metadata and chunk_top10 setting differences."
        )

    current_fingerprint = calibration_fingerprint(
        retrieval_settings,
        manifest,
        dev_sha256=dev_sha256,
        oos_sha256=oos_sha256,
        rerank_top_n=int(retrieval_settings["reranker"]["top_n"]),
    )
    return source_fingerprint, current_fingerprint


def _with_fingerprint_provenance(
    calibration: dict[str, Any],
    *,
    source_fingerprint: str,
    current_fingerprint: str,
    current_oos_sha256: str,
) -> dict[str, Any]:
    migrated = deepcopy(calibration)
    migrated["config_sha256"] = current_fingerprint
    data_sha256 = dict(migrated.get("data_sha256", {}))
    data_sha256["oos"] = current_oos_sha256
    migrated["data_sha256"] = data_sha256
    provenance = dict(migrated.get("provenance", {}))
    provenance["fingerprint_migration"] = {
        "source_predictions_config_sha256": source_fingerprint,
        "current_config_sha256": current_fingerprint,
        "historical_oos_sha256": T09_OOS_SHA256,
        "current_oos_sha256": current_oos_sha256,
        "source_t09_commit": T09_COMMIT,
        "reason": (
            "OOS rows gained oos_split metadata and retrieval.yaml gained "
            "rerank_candidate_mode=chunk_top10; retrieval selection/scoring code is unchanged."
        ),
        "method": "Metadata-only migration using qid-matched saved retrieval scores; no retrieval rerun.",
        "accepted_limitations": [
            "Historical reranker weights have no content hash for byte-for-byte comparison.",
            "The historical OOS JSONL is unavailable for independent row-by-row comparison.",
        ],
    }
    migrated["provenance"] = provenance
    return migrated


def _write_calibration_pair_atomically(
    calibration_path: Path,
    metrics_path: Path,
    calibration: dict[str, Any],
) -> None:
    if calibration_path.resolve() == metrics_path.resolve():
        raise ValueError("Calibration and metrics artifacts must be separate files.")
    content = (json.dumps(calibration, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    destinations = (calibration_path, metrics_path)
    originals = {path: path.read_bytes() for path in destinations}
    staged: dict[Path, Path] = {}
    replaced: list[Path] = []
    rollback_staged: list[Path] = []
    try:
        for path in destinations:
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{path.name}.",
                suffix=".tmp",
                dir=path.parent,
            )
            temporary = Path(temporary_name)
            staged[path] = temporary
            with os.fdopen(descriptor, "wb") as file:
                file.write(content)
        for path in destinations:
            os.replace(staged[path], path)
            replaced.append(path)
    except OSError as error:
        rollback_errors: list[OSError] = []
        for path in reversed(replaced):
            try:
                descriptor, temporary_name = tempfile.mkstemp(
                    prefix=f".{path.name}.rollback.",
                    suffix=".tmp",
                    dir=path.parent,
                )
                temporary = Path(temporary_name)
                rollback_staged.append(temporary)
                with os.fdopen(descriptor, "wb") as file:
                    file.write(originals[path])
                os.replace(temporary, path)
            except OSError as rollback_error:
                rollback_errors.append(rollback_error)
        if rollback_errors:
            raise RuntimeError(
                "Calibration pair update failed and rollback was incomplete."
            ) from error
        raise
    finally:
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)
        for temporary in rollback_staged:
            temporary.unlink(missing_ok=True)


def _require_linux_runtime() -> None:
    if os.name != "posix":
        raise RuntimeError(
            "Calibration fingerprint migration must run in the Linux tools container."
        )


def migrate_calibration_artifacts(
    root: Path = ROOT,
    *,
    expected_current_fingerprint: str | None = None,
) -> str:
    """Update only calibration fingerprint provenance, preserving scores and metrics."""
    _require_linux_runtime()
    processed = root / "data" / "processed"
    calibration_path = root / "index" / "calibration.json"
    metrics_path = root / "results" / "calibration" / "metrics.json"
    retrieval_path = root / "configs" / "retrieval.yaml"
    with retrieval_path.open(encoding="utf-8") as file:
        retrieval_settings = yaml.safe_load(file)
    if not isinstance(retrieval_settings, dict):
        raise TypeError("configs/retrieval.yaml must contain a mapping.")
    with (root / "index" / "small" / "structure" / "manifest.json").open(encoding="utf-8") as file:
        manifest = json.load(file)
    dev_questions = read_jsonl(processed / "questions_dev.jsonl")
    oos_questions = read_jsonl(processed / "oos_questions.jsonl")
    predictions = read_jsonl(root / "results" / "calibration" / "predictions.jsonl")
    dev_sha256 = sha256_file(processed / "questions_dev.jsonl")
    oos_sha256 = sha256_file(processed / "oos_questions.jsonl")
    source_fingerprint, current_fingerprint = _saved_prediction_fingerprint(
        predictions,
        dev_questions,
        oos_questions,
        retrieval_settings,
        manifest,
        dev_sha256=dev_sha256,
        oos_sha256=oos_sha256,
    )
    if (
        expected_current_fingerprint is not None
        and current_fingerprint != expected_current_fingerprint
    ):
        raise ValueError("Runtime fingerprint does not match the independently verified value.")

    calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    if calibration != metrics:
        raise ValueError("Calibration and metrics artifacts differ; refusing a partial migration.")
    original_tau = calibration["tau"]
    original_metrics = deepcopy(calibration["metrics"])
    migrated = _with_fingerprint_provenance(
        calibration,
        source_fingerprint=source_fingerprint,
        current_fingerprint=current_fingerprint,
        current_oos_sha256=oos_sha256,
    )
    if migrated["tau"] != original_tau or migrated["metrics"] != original_metrics:
        raise RuntimeError("Metadata migration unexpectedly changed tau or calibration metrics.")
    _write_calibration_pair_atomically(calibration_path, metrics_path, migrated)
    return current_fingerprint


def choose_threshold(scores: list[float], labels: list[bool]) -> dict[str, int | float]:
    if len(scores) != len(labels) or not scores:
        raise ValueError("Calibration scores and labels must be equal, non-empty lists.")
    if not any(labels) or all(labels):
        raise ValueError("Calibration requires both answerable and OOS labels.")
    answerable_count = sum(labels)
    oos_count = len(labels) - answerable_count
    best: dict[str, int | float] | None = None
    for step in range(101):
        threshold = step / 100
        predicted = [score >= threshold for score in scores]
        tp = sum(label and prediction for label, prediction in zip(labels, predicted, strict=True))
        fp = sum(
            not label and prediction for label, prediction in zip(labels, predicted, strict=True)
        )
        fn = answerable_count - tp
        tn = oos_count - fp
        recall = tp / answerable_count
        if recall < 0.9:
            continue
        precision = tp / (tp + fp) if tp + fp else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        current: dict[str, int | float] = {
            "threshold": threshold,
            "precision_answerable": precision,
            "recall_answerable": recall,
            "f1_answerable": f1,
            "oos_rejection_rate": tn / oos_count,
            "answerable_count": answerable_count,
            "oos_count": oos_count,
            "true_positive": tp,
            "false_positive": fp,
            "false_negative": fn,
            "true_negative": tn,
            "recall_floor": 0.9,
        }
        if (
            best is None
            or f1 > best["f1_answerable"]
            or (f1 == best["f1_answerable"] and threshold > best["threshold"])
        ):
            best = current
    if best is None:
        raise ValueError("No threshold meets the dev recall floor.")
    return best


def main() -> None:
    _require_linux_runtime()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    splits_path = RESULTS / "splits.json"
    oos_path = PROCESSED / "oos_questions.jsonl"
    pool_path = PROCESSED / "questions_pool.jsonl"
    all_questions_path = PROCESSED / "questions.jsonl"
    dev_path = PROCESSED / "questions_dev.jsonl"
    test_path = PROCESSED / "questions_test300.jsonl"
    small_articles_path = ROOT / "data" / "small" / "articles.jsonl"
    predictions_path = RESULTS / "calibration" / "predictions.jsonl"
    calibration_path = ROOT / "index" / "calibration.json"
    metrics_path = RESULTS / "calibration" / "metrics.json"

    splits = json.loads(splits_path.read_text(encoding="utf-8"))
    oos = read_jsonl(oos_path)
    all_questions = {str(row["qid"]): row for row in read_jsonl(all_questions_path)}
    predictions = read_jsonl(predictions_path)
    dev_questions = read_jsonl(dev_path)
    retrieval_settings = yaml.safe_load(
        (ROOT / "configs" / "retrieval.yaml").read_text(encoding="utf-8")
    )
    if not isinstance(retrieval_settings, dict):
        raise TypeError("configs/retrieval.yaml must contain a mapping.")
    manifest = json.loads(
        (ROOT / "index" / "small" / "structure" / "manifest.json").read_text(encoding="utf-8")
    )
    prediction_fields = {"split", "qid", "kind", "answerable", "score", "config_sha256"}
    for row in predictions:
        missing = prediction_fields - row.keys()
        if missing:
            raise ValueError(f"Calibration prediction missing fields: {sorted(missing)}")
    dev_sha256 = sha256_file(dev_path)
    source_fingerprint, _ = _saved_prediction_fingerprint(
        predictions,
        dev_questions,
        oos,
        retrieval_settings,
        manifest,
        dev_sha256=dev_sha256,
        oos_sha256=sha256_file(oos_path),
    )
    prediction_by_qid = {str(row["qid"]): row for row in predictions}
    oos_ids = {str(row["qid"]) for row in oos}
    if not oos_ids.issubset(prediction_by_qid):
        raise ValueError("Saved calibration scores are missing OOS qids.")

    heldout: dict[str, list[dict[str, Any]]] = {}
    off_topic: list[dict[str, Any]] = []
    for row in oos:
        if row["kind"] == "held_out_law":
            law_key = row.get("law_key")
            if not isinstance(law_key, str):
                original = all_questions.get(str(row["qid"]))
                gold = original.get("gold", []) if original else []
                law_keys_for_question = {str(label["law_key"]) for label in gold}
                if len(law_keys_for_question) != 1:
                    raise ValueError(f"Cannot determine one held-out law for qid {row['qid']}.")
                law_key = next(iter(law_keys_for_question))
            heldout.setdefault(law_key, []).append(row)
        elif row["kind"] == "off_topic":
            off_topic.append(row)
        else:
            raise ValueError(f"Unexpected OOS kind: {row.get('kind')}")
    if len(off_topic) != 30 or len(heldout) != 10:
        raise ValueError("Expected 30 off-topic questions and 10 held-out laws.")

    randomizer = random.Random(SEED)
    law_keys = sorted(heldout)
    randomizer.shuffle(law_keys)
    law_keys.sort(key=lambda key: -len(heldout[key]))
    cal_laws: set[str] = set()
    eval_laws: set[str] = set()
    cal_count = 0
    eval_count = 0
    for law_key in law_keys:
        if cal_count <= eval_count:
            cal_laws.add(law_key)
            cal_count += len(heldout[law_key])
        else:
            eval_laws.add(law_key)
            eval_count += len(heldout[law_key])
    randomizer.shuffle(off_topic)
    cal_off_ids = {str(row["qid"]) for row in off_topic[:15]}

    repartitioned: list[dict[str, Any]] = []
    for row in oos:
        updated = dict(row)
        if row["kind"] == "off_topic":
            updated["oos_split"] = "cal" if str(row["qid"]) in cal_off_ids else "eval"
        else:
            original = all_questions[str(row["qid"])]
            law_key = str(original["gold"][0]["law_key"])
            updated["oos_split"] = "cal" if law_key in cal_laws else "eval"
        repartitioned.append(updated)
    repartitioned_oos_sha256 = sha256_jsonl(repartitioned)

    dev_predictions = [
        row for row in predictions if row.get("split") == "dev" and row.get("answerable") is True
    ]
    cal_predictions = [
        prediction_by_qid[str(row["qid"])] for row in repartitioned if row["oos_split"] == "cal"
    ]
    if len(dev_predictions) != 200 or len(cal_predictions) != cal_count + 15:
        raise ValueError("Saved predictions do not match the required dev/OOS-cal counts.")
    calibration_rows = dev_predictions + cal_predictions
    new_metrics = choose_threshold(
        [float(row["score"]) for row in calibration_rows],
        [bool(row["answerable"]) for row in calibration_rows],
    )
    threshold = float(new_metrics["threshold"])
    eval_rows = [
        (row, prediction_by_qid[str(row["qid"])])
        for row in repartitioned
        if row["oos_split"] == "eval"
    ]
    eval_by_kind: dict[str, dict[str, int]] = {}
    for row, prediction in eval_rows:
        kind = str(row["kind"])
        counts = eval_by_kind.setdefault(kind, {"rejected": 0, "total": 0})
        counts["total"] += 1
        counts["rejected"] += int(float(prediction["score"]) < threshold)
    tp = sum(float(row["score"]) >= threshold for row in dev_predictions)
    fn = len(dev_predictions) - tp
    fp = sum(float(prediction["score"]) >= threshold for _, prediction in eval_rows)
    tn = len(eval_rows) - fp

    splits["split_counts"]["oos_cal"] = sum(row["oos_split"] == "cal" for row in repartitioned)
    splits["split_counts"]["oos_eval"] = sum(row["oos_split"] == "eval" for row in repartitioned)
    splits["split_counts"]["oos_cal_by_kind"] = {
        kind: sum(row["oos_split"] == "cal" and row["kind"] == kind for row in repartitioned)
        for kind in ("held_out_law", "off_topic")
    }
    splits["split_counts"]["oos_eval_by_kind"] = {
        kind: sum(row["oos_split"] == "eval" and row["kind"] == kind for row in repartitioned)
        for kind in ("held_out_law", "off_topic")
    }
    splits["hashes"]["oos"] = repartitioned_oos_sha256
    write_json(splits_path, splits)

    small_laws: set[str] = set()
    article_types: dict[tuple[str, str], str] = {}
    for article in read_jsonl(small_articles_path):
        law_key = str(article["law_key"])
        small_laws.add(law_key)
        article_types[(law_key, str(article["article_id"]))] = str(article["law_type"])
    pool = read_jsonl(pool_path)
    filtered: list[dict[str, Any]] = []
    by_type: Counter[str] = Counter()
    questions_by_type: Counter[str] = Counter()
    for question in pool:
        gold = question.get("gold")
        if not isinstance(gold, list) or not gold:
            continue
        if all(
            (str(label["law_key"]), str(label["article_id"])) in article_types for label in gold
        ):
            filtered.append(question)
            question_types = {
                article_types[(str(label["law_key"]), str(label["article_id"]))] for label in gold
            }
            for law_type in question_types:
                questions_by_type[law_type] += 1
            for label in gold:
                by_type[article_types[(str(label["law_key"]), str(label["article_id"]))]] += 1
    filtered_path = PROCESSED / "questions_pool_in_small.jsonl"
    write_jsonl(filtered_path, filtered)

    old_calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
    old_tau = float(old_calibration["tau"])
    result = {
        "schema_version": 1,
        "date": "2026-12-14",
        "calibration": {
            "old_tau": old_tau,
            "new_tau": threshold,
            "fit_splits": ["dev", "oos_cal"],
            "fit_counts": {"dev": len(dev_predictions), "oos_cal": len(cal_predictions)},
            "metrics": new_metrics,
            "oos_eval_rejection": eval_by_kind,
            "confusion_on_dev_and_oos_eval": {
                "TP": tp,
                "FN": fn,
                "TN": tn,
                "FP": fp,
            },
            "heldout_fp_article_analysis": "Deferred: saved predictions do not include retrieved articles.",
            "oos_sha256": splits["hashes"]["oos"],
            "dev_sha256": sha256_file(dev_path),
            "rerank_candidate_mode": "chunk_top10",
        },
        "oos_partition": {
            "seed": SEED,
            "heldout_cal_laws": sorted(cal_laws),
            "heldout_eval_laws": sorted(eval_laws),
            "heldout_counts": {"cal": cal_count, "eval": eval_count},
            "off_topic_counts": {"cal": 15, "eval": 15},
        },
        "pool_in_small": {
            "pool_total": len(pool),
            "eligible_count": len(filtered),
            "eligible_fraction": len(filtered) / len(pool),
            "question_label_law_type_counts": dict(sorted(by_type.items())),
            "questions_by_law_type": dict(sorted(questions_by_type.items())),
            "sha256": sha256_file(filtered_path),
        },
        "integrity": {
            "dev_sha256": splits["hashes"]["dev"],
            "test300_sha256": splits["hashes"]["test300"],
            "pool_sha256": splits["hashes"]["pool"],
            "small_articles_sha256": splits["hashes"]["small_articles"],
            "dev_unchanged": sha256_file(dev_path) == splits["hashes"]["dev"],
            "test300_unchanged": sha256_file(test_path) == splits["hashes"]["test300"],
            "pool_unchanged": sha256_file(pool_path) == splits["hashes"]["pool"],
            "small_article_count": len(article_types),
            "small_law_count": len(small_laws),
        },
    }
    write_json(RESULTS / "day4_phase0.json", result)

    old_calibration.update(
        {
            "created_at": "2026-12-14",
            "tau": threshold,
            "calibration_splits": ["dev", "oos_cal"],
            "data_sha256": {
                **old_calibration.get("data_sha256", {}),
                "dev": dev_sha256,
                "oos": repartitioned_oos_sha256,
            },
            "metrics": new_metrics,
            "counts": {
                **old_calibration.get("counts", {}),
                "oos_cal": len(cal_predictions),
                "oos_eval": len(eval_rows),
            },
        }
    )
    _, current_fingerprint = _saved_prediction_fingerprint(
        predictions,
        dev_questions,
        repartitioned,
        retrieval_settings,
        manifest,
        dev_sha256=dev_sha256,
        oos_sha256=repartitioned_oos_sha256,
    )
    migrated_calibration = _with_fingerprint_provenance(
        old_calibration,
        source_fingerprint=source_fingerprint,
        current_fingerprint=current_fingerprint,
        current_oos_sha256=repartitioned_oos_sha256,
    )
    write_jsonl(oos_path, repartitioned)
    _write_calibration_pair_atomically(
        calibration_path,
        metrics_path,
        migrated_calibration,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
