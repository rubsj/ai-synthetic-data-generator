# Day 1 Session Notes — Fix the Instrument

Branch: `day-1` · Plan: `docs/plans/day-1-plan.md` · API spend: 0 calls

## Phase 1

### 1.1 — R1 forensics (complete)

`scripts/forensics_baseline_run.py`, run against committed baseline-run artifacts.
No API calls; `data/cache/` unchanged at 176 files.

```
R1 forensics — baseline run, v2 -> v2_corrected
==========================================================
A. records with byte-identical content : 30/30
B. records tagged 'v2_corrected'     : 0/30
C. identical judge label vectors       : 30/30
==========================================================
VERDICT: correction stage produced no output.
```

**Root cause characterised.** All 30 v2_corrected records are byte-identical to their
v2 inputs and none carries the `v2_corrected` tag that `correct_batch()` stamps on a
record it actually rewrites. The correction stage produced nothing.

**The re-judge is exonerated, and the reasoning matters more than the verdict.** The
judge cache key is an MD5 of the judge prompt, whose user half embeds the full record
JSON (`evaluator.py:116-117` via `_build_judge_user_prompt`). Identical content
therefore *must* yield identical verdicts — check C is the cache working correctly,
not evidence of a defect. Had the re-judge been at fault the signature would have been
the opposite pairing: content changed (A < 30, B = 30) with labels identical (C = 30).

**Prime suspect for the trigger:** the catch-all at `corrector.py:245`, which logs a
failed correction and appends the original record, converting "this stage failed" into
"this stage had nothing to do". Item 1.2 confirms this with a raising stub client.

### 1.6 — judge cache docstring (complete)

`evaluator.py:113-114` claimed the cache key combines the judge prompt *and* the record
`trace_id`. It does not — `trace_id` appears nowhere in the hashed string. The false
claim is what makes "stale cache" sound plausible, so it is corrected in place, and the
replacement states the two consequences that actually follow: a stability re-judge (R6)
must bypass the cache or it measures the cache's determinism rather than the judge's,
and identical verdicts across a correction stage are evidence about content, not about
the judge.

`tests/test_evaluator.py`: 43 passed. `ruff check`: clean.

### 1.2-1.5 — red invariant tests (complete)

All four in `tests/test_correction_invariant.py`, stub clients only, every test patches
`_CACHE_DIR` to `tmp_path` and passes `use_cache=False` — zero API calls, `data/cache/`
unchanged at 176 files.

- **1.2** `test_current_catchall_reproduces_no_op` — a raising stub client reproduces the
  baseline run's exact signature (records byte-identical, `template_version` untouched).
  Passes today; pins the bug until 2.5 deletes it.
- **1.3** `test_raises_when_no_record_changed` — imports `CorrectionNoOpError` inside the
  test body. Fails today with a clean `ImportError` scoped to this one test; the other
  three tests in the file still collect and run.
- **1.4** `test_reports_per_record_outcomes` — stub fails 2 of 5 records; asserts
  `result.corrected == 3` and `result.failed == 2`. Fails today (`AttributeError` — 
  `correct_batch()` still returns a bare list, not a result object).
- **1.5** `test_evaluate_batch_accounts_for_failures` — stub fails 2 of 5 evaluations;
  asserts `result.total == 5`, `result.failed == 2`, `len(result.records) == 3`. Fails
  today (`AttributeError` — same list-vs-result-object gap on the evaluator side).

Full suite: 210 passed, 3 failed (exactly 1.3/1.4/1.5) — no other regressions.
`ruff check` clean.

## Phase 1: Forensics & red invariant tests

- **Built:** `scripts/forensics_baseline_run.py` (1.1); `src/evaluator.py:110-127` docstring
  fix (1.6); `tests/test_correction_invariant.py` — four tests (1.2-1.5).
- **Why:** red-first, so the Phase 2 fix (CorrectionNoOpError, per-record outcome
  accounting) has a failing target instead of being validated only after the fact.
  1.3's in-body import (rather than module-top) keeps 1.2/1.4/1.5 collectible today —
  a module-top import of a symbol that doesn't exist yet would collection-error the
  whole file and hide the other three tests' real (and correct) red/green status.
- **Surprising:** running the *existing* suite (not the new file) mutates two committed
  `data/cache/*.json` files — `tests/test_corrector.py`'s `TestCorrectBatch` tests pass
  `use_cache=False` but don't patch `_CACHE_DIR`, and `use_cache=False` only skips the
  cache *read* in `correct_record()` — the write (`_save_correction_cache`) is
  unconditional. Reverted with `git checkout --` before committing; not introduced by
  today's diff, flagged here as pre-existing test hygiene debt for whoever next touches
  `test_corrector.py` (item 2.6 already does).
- **Deferred:** edge cases named in the plan (all-clean batch must not raise;
  missing-judge-result counts as `skipped` not `failed`) are Phase 2's job (2.3) — not
  tested here since `CorrectionNoOpError` and the outcome types don't exist yet.
- **ADR candidate:** no — this phase implements ADR-006 items already accepted, no new
  architectural decision surfaced.

**Phase 2 scope note (from the Surprising finding above):** item 2.6, while rewriting
`tests/test_corrector.py`'s `TestCorrectBatch` tests for the new `CorrectionStageResult`
return type, should also patch `_CACHE_DIR` to `tmp_path` in those same tests — closes
the real-`data/cache/`-write gap found today. This does not change 2.6's proof command or
scope in the plan; it's a sub-detail of work already scheduled there.
