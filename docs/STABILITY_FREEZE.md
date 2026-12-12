# Stability freeze — 2026-12-12 13:30 local

**Code at freeze:** `98ba047` on `origin/main` (docs-only lock commit follows)
**Live:** Cloud Run `contextflow-durable`, image `ft11`, revision `contextflow-durable-00020-m4z`, `CF_SEED_E2E=0`
**Claim:** Mock local bar plus paced live smokes. Not production accuracy. Gate frozen (TAU / DELTA / HYST untouched).

## Local bar (Mock)

| Check | Exit |
|-------|------|
| `pytest -m "trust or integration or h2 or organic"` (70 passed, 1 skipped) | 0 |
| Product slices: seed off, forget, quiet memory, rollup, catalog import (15 passed) | 0 |
| `python -m eval.discrimination.run_cases` | 0 |
| `python -m eval.organic.run` | 0 |
| `python -m eval.ten_workstream.catalog_revive` | 0 |

All must be 0 for this freeze to be green.

## Live smokes (last green on the frozen service)

| Smoke | Result |
|-------|--------|
| `eval.cloud_poc.ft8_page_smoke` (page controls incl. Forget) | 7/7 |
| `eval.cloud_poc.ft10_loop_smoke` (kept line, import paused, SWITCH, Forget stays gone) | 15/15 |
| Fresh chat empty, Warm-up still offered | 4/4 |

## What reopening needs

Change only for a field miss or a deliberate slice from `docs/WEAVE_PLAN.md`. Each reopening re-runs this bar and appends a new stamp here.

## Stamp — 2026-12-12 weave W0–W4

Deliberate weave slices, gate untouched. Not deployed. Live service is still `contextflow-durable-00020-m4z` (ft11, seeds off).

| Check | Exit |
|-------|------|
| `pytest -m "trust or integration or h2 or organic"` (70 passed, 1 skipped) | 0 |
| Product slices plus weave tests (32 passed) | 0 |
| `python -m eval.discrimination.run_cases` (33/33) | 0 |
| `python -m eval.organic.run` (6/6) | 0 |
| `python -m eval.ten_workstream.catalog_revive` (4/4) | 0 |
| `python -m eval.weave.run` (precision 1.0, recall 0.682, abstain 1.0, evidence_ok 1.0, surfaced 15/22) | 0 |

W5 not started: recall is above 0.6. Recurrence gold is 4 of 5.
