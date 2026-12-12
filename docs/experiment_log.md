# Experiment log

## Day 1: T00-T03

- T00: Docker images built; tools CLI, Compose configuration, API health, and web response verified.
- T01: configuration/cache tests, lint, and formatting checks passed.
- T02: local embedding and reranker loaded offline; model weights were not downloaded. Measurements and selected settings are generated in [hardware_report.md](./hardware_report.md) from [hardware_benchmark.json](../results/hardware_benchmark.json).
- T03: local dataset normalized and acceptance invariants checked. Measured counts and source/license notes are generated in [data_card.md](./data_card.md) from [data_summary.json](../results/data_summary.json).

Metrics are kept in the generated reports and `results/`; this log intentionally does not duplicate or round them.
- T04: deterministic `test300`/`dev`/`pool`, held-out/OOS, and tiny/small corpus artifacts generated; exact sizes and hashes are in `results/splits.json`.
- T05: deterministic `fixed` and `structure` chunks generated for `small` and `tiny`; structure reconstruction and chunk-ID uniqueness checks passed.
