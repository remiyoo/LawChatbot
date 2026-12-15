# Day 4 acceptance evidence

The root-level evidence files have been organized by purpose. The compact
automated verification summary is in
[`verification/validation-summary.json`](./verification/validation-summary.json).
The detailed path map and pre/post-cleanup inventory are retained locally and
intentionally excluded from Git because they contain detailed internal
inventory information. Raw logs, archived evidence, and screenshots are also
local acceptance records, not part of a clean-clone reproduction bundle.

## Directories

- `backend/`: API and SQLite persistence evidence.
- `calibration/`: calibration fingerprint and metadata-migration evidence.
- `index/`: index fingerprint compatibility and static-preflight evidence.
- `retrieval/`: real retrieval smoke requests, responses, health checks, and historical failures.
- `sse/`: real API chat-fallback evidence and isolated SSE fixture evidence.
- `verification/`: lint, test, build, integrity, and path-mapping records.
- `archive/`: byte-preserved duplicate logs, intermediate screenshots, and superseded diagnostic logs.
- `ui_bugfix/` and `ui_refinement/`: existing browser-fixture evidence; left in place.

## Interpreting acceptance evidence

- `retrieval/index-fingerprint-smoke-*` and `sse/index-fingerprint-chat-*` are from real API runtime checks. The chat case is search fallback with the LLM unavailable; it is not a generated answer.
- `retrieval/real-smoke-*` includes historical real-runtime failures and their integrity records.
- `sse/sse-check-search-fallback.log`, the nginx traces, and `sse/stream-before-fix*` belong to isolated fixture tests. They are mocked evidence, not real retrieval or LLM generation.
- The screenshots under `archive/`, `ui_bugfix/`, and `ui_refinement/` are browser-fixture or intermediate UI evidence. The owner separately confirmed the two current manual UI fixes; that is not real generated-answer/citation acceptance.
- `verification/` logs are automated checks, not browser or runtime acceptance.

## Deferred paths

`compose-sse-test.yml` and `nginx-sse-test.conf` remain at this directory's root.
The Compose file parses, but its current bind source resolves to
`results/day4_acceptance/results/day4_acceptance/nginx-sse-test.conf`, which does
not exist. Moving or repairing this executable fixture would change its
configuration; it was left unchanged and no fixture service was started.

`check_split.py` remains unchanged at the repository root as a deferred cleanup
candidate. No evidence was deleted; Day 4 is not marked complete. Real
generated-answer and citation acceptance remains pending. Reproducing the
runtime also requires locally supplied datasets, indexes, model weights, and
calibration artifacts that are not included in Git.
