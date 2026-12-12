"""Create deterministic Day 2 evaluation data from the normalized local dataset."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from legalrag.config import load_settings
from legalrag.data.split import SplitConfig, create_splits


def _record_decision(path: Path, result: dict[str, Any]) -> None:
    heading = "### T04: measured small-corpus size"
    section = "\n".join(
        [
            heading,
            "",
            f"- Verified on {date.today().isoformat()} from `results/splits.json`.",
            (
                f"- Minimum required corpus: {result['small_minimum_law_count']} laws, "
                f"{result['small_minimum_article_count']} articles."
            ),
            (
                f"- Selected small corpus: {result['small_law_count']} laws, "
                f"{result['small_article_count']} articles, including "
                f"{result['small_noise_law_count']} noise laws."
            ),
            (
                "- Held-out laws are excluded from tiny/small using canonical law keys "
                "and alias IDs; see `heldout_laws` in `results/splits.json`."
            ),
        ]
    )
    content = path.read_text(encoding="utf-8")
    if heading in content:
        start = content.index(heading)
        end = content.find("\n### ", start + len(heading))
        if end == -1:
            content = content[:start].rstrip()
        else:
            content = content[:start].rstrip() + content[end:]
    path.write_text(content.rstrip() + "\n\n" + section + "\n", encoding="utf-8")


def _record_experiment(path: Path) -> None:
    entry = (
        "- T04: deterministic `test300`/`dev`/`pool`, held-out/OOS, and tiny/small corpus "
        "artifacts generated; exact sizes and hashes are in `results/splits.json`."
    )
    content = path.read_text(encoding="utf-8")
    lines = [line for line in content.splitlines() if not line.startswith("- T04:")]
    path.write_text("\n".join(lines).rstrip() + "\n" + entry + "\n", encoding="utf-8")


def main() -> None:
    settings = load_settings()
    config = SplitConfig(**settings["split"])
    results = create_splits(
        data_root=settings["paths"]["data"],
        results_root=settings["paths"]["results"],
        config=config,
    )
    _record_decision(Path("docs/decisions.md"), results)
    _record_experiment(Path("docs/experiment_log.md"))
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
