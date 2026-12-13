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

## E1: BM25, dense và hybrid trên dev

Generated from `results/runs/e01_bm25_dense_hybrid/metrics.json` (200 queries; no values rounded).

| Variant | hit@1 | hit@5 | hit@10 | recall@1 | recall@5 | recall@10 | mrr | ndcg@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| bm25 | 0.575 | 0.805 | 0.87 | 0.5725 | 0.7966666666666667 | 0.8616666666666667 | 0.6768531746031745 | 0.7207397866890701 |
| dense | 0.595 | 0.87 | 0.91 | 0.5866666666666667 | 0.8591666666666667 | 0.8991666666666667 | 0.7094623015873013 | 0.7525241092330509 |
| hybrid | 0.62 | 0.875 | 0.925 | 0.6175 | 0.8666666666666667 | 0.9166666666666667 | 0.7247539682539685 | 0.7694095845775402 |

## E2: fixed so với structure trên dev (hybrid, không rerank)

Generated from `results/runs/e02_fixed/metrics.json`, `results/runs/e02_structure/metrics.json` (200 queries; no values rounded).

| Variant | hit@1 | hit@5 | hit@10 | recall@1 | recall@5 | recall@10 | mrr | ndcg@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | 0.61 | 0.86 | 0.92 | 0.6075 | 0.8516666666666667 | 0.9116666666666667 | 0.7125297619047619 | 0.7593238953063919 |
| structure | 0.62 | 0.875 | 0.925 | 0.6175 | 0.8666666666666667 | 0.9166666666666667 | 0.7247539682539685 | 0.7694095845775402 |

## E3: rerank bật/tắt trên dev (hybrid, structure)

Generated from `results/runs/e03_rerank_off/metrics.json`, `results/runs/e03_rerank_on/metrics.json` (200 queries; no values rounded).

| Variant | hit@1 | hit@5 | hit@10 | recall@1 | recall@5 | recall@10 | mrr | ndcg@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| rerank_off | 0.62 | 0.875 | 0.925 | 0.6175 | 0.8666666666666667 | 0.9166666666666667 | 0.7247539682539685 | 0.7694095845775402 |
| rerank_on | 0.805 | 0.905 | 0.915 | 0.7991666666666667 | 0.8966666666666667 | 0.9066666666666667 | 0.8501388888888887 | 0.861704383755888 |
- T07: E1 (BM25/dense/hybrid), E2 (fixed/structure) và E3 (rerank bật/tắt) đã chạy trên dev; không chạy tập test.
