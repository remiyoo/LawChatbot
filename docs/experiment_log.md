# Experiment log

## Day 1: T00-T03

- T00: Docker images built; tools CLI, Compose configuration, API health, and web response verified.
- T01: configuration/cache tests, lint, and formatting checks passed.
- T02: local embedding and reranker loaded offline; model weights were not downloaded. Measurements and selected settings are generated in [hardware_report.md](./hardware_report.md) from [hardware_benchmark.json](../results/hardware_benchmark.json).
- T03: local dataset normalized and acceptance invariants checked. Measured counts and source/license notes are generated in [data_card.md](./data_card.md) from [data_summary.json](../results/data_summary.json).

Metrics are kept in the generated reports and `results/`; this log intentionally does not duplicate or round them.
- T04: deterministic `test300`/`dev`/`pool`, held-out/OOS, and tiny/small corpus artifacts generated; exact sizes and hashes are in `results/splits.json`.
- T05: deterministic `fixed` and `structure` chunks generated for `small` and `tiny`; structure reconstruction and chunk-ID uniqueness checks passed.

- T06: BM25 and dense indexes built for small and tiny; tiny smoke and E1 dev completed; index timings are generated in `hardware_report.md`; official test was not run.

## E1: BM25 vs dense on dev

Generated from `results/runs/e01_bm25_vs_dense/metrics.json` (200 queries; no values rounded).

| Backend | hit@1 | hit@5 | hit@10 | recall@1 | recall@5 | recall@10 | mrr | ndcg@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| bm25 | 0.575 | 0.805 | 0.87 | 0.5725 | 0.7966666666666667 | 0.8616666666666667 | 0.6768531746031745 | 0.7207397866890701 |
| dense | 0.595 | 0.87 | 0.91 | 0.5866666666666667 | 0.8591666666666667 | 0.8991666666666667 | 0.7094623015873013 | 0.7525241092330509 |
