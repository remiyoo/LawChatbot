# Data card

## Source and use

- Dataset: `GreenNode/zalo-ai-legal-text-retrieval-vn` (MTEB/BEIR format).
- Original source: Zalo AI Challenge 2021; retain both source attributions.
- License metadata: mit
- Usage terms for the original Zalo AI Challenge data are not included in the staged dataset card; verify them before redistribution.
- Snapshot: legal texts through 2021; retrieval labels are dataset labels, not current legal advice.

## Measured data summary

Counts below are generated from the normalized dataset and recorded in `results/data_summary.json`.

- Corpus records before canonical-key merging: 61425
- Articles after canonical-key merging: 61035
- Remaining duplicate-content groups: 441
- Unique questions with labels: 3196
- Questions without labels: 0
- Questions containing the penalty keyword: 658

## Small-corpus scope limitation

- The selected small corpus contains 320 laws: 256 target laws (10,947 articles; 91.6%) plus 64 noise laws (1,004 articles; 8.4%), for 11,951 articles total. Noise laws are 25% of the target-law count and 20% of all laws. Because corpus construction focuses on target laws, small may be easier than the full corpus; no full-corpus comparison has been run to establish this. E1–E3 results apply only to small.
- Pool questions whose every labelled article exists in small are counted in `results/day4_phase0.json`; the filtered source is `data/processed/questions_pool_in_small.jsonl`.
