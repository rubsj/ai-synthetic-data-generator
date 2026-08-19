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

## Phase 2: RunContext & failure accounting

- **Built:** `src/run_context.py` (new) — `RunContext` (`run_id`, `started_at`,
  `generator_model`, `judge_model`, `api_calls` counter, `record_call()` raising
  `CallCeilingExceeded` past 1,000, `run_dir` property, `stage_ledger`),
  `CorrectionStageResult`, `EvaluationStageResult`. Both result types expose `total` as a
  computed property with a different formula per type, documented inline (see Why). 100%
  covered (`tests/test_run_context.py`, 20 tests). `src/corrector.py:185-297` —
  `CorrectionNoOpError` + `correct_batch()` rewritten to return `CorrectionStageResult` with
  per-record outcome tracking (corrected/clean/failed/skipped), catch-all deleted, raises
  when flagged failures exist and nothing changed. `src/evaluator.py` — `evaluate_batch()`
  rewritten to return `EvaluationStageResult`, catch-all deleted; every consumer of both
  functions' return values updated for the new types — `run_full_pipeline()`'s five call
  sites (`corrector.py:699-744`) *and* `evaluator.py`'s own `__main__` CLI entrypoint. Item
  1.2's test deleted from `tests/test_correction_invariant.py` (2.5). `tests/test_corrector.py`
  / `tests/test_evaluator.py` updated for the new signatures, plus `_create_client` tests for
  both modules and a `cohen_kappa_score`-exception-branch test (2.6).
- **Why:** `changed_count`/`total` are computed properties derived from the stored outcome
  counts, never separately-stored fields — makes it structurally impossible to construct a
  `CorrectionStageResult`/`EvaluationStageResult` where a derived count disagrees with the
  counts it's derived from (the exact "two numbers, one fact, silently diverge" shape that
  caused R1). `EvaluationStageResult` deliberately does *not* carry `clean`/`skipped` fields:
  evaluation doesn't correct or skip anything — it either judges a record or the judge call
  fails — so forcing a four-outcome vocabulary onto both types would add fields that are
  always zero. This is also why the plan's `RecordOutcome` Literal (meant to be that shared
  four-outcome vocabulary) isn't in the final code: it was declared exactly as the plan
  specified but never actually referenced by either type's fields — `CorrectionStageResult`'s
  counts are plain `int`s, not typed against it, and `EvaluationStageResult` never used it at
  all. Confirmed dead via `grep -rn "RecordOutcome" src/ tests/` before removing it (52→50
  statements in `run_context.py`, still 100% covered). The accounting need item 2.2 exists for
  — per-outcome counts on both types — is still fully delivered by the named `int` fields.
  `total`'s two formulas (`len(records)` on `CorrectionStageResult`, since every outcome —
  corrected, clean, failed, skipped — gets appended to `records`; `len(records) + failed` on
  `EvaluationStageResult`, since a failed evaluation has no `JudgeResult` to append) compute
  the same *concept* — "records this stage processed" — but aren't interchangeable, so both
  properties carry a docstring warning against assuming `len(result.records) == result.total`
  holds for both types.
- **Surprising:** four things worth carrying forward. (1) The exact scenario item 1.3's
  invariant pins — a single flagged record whose correction call fails — was the *literal*
  scenario an already-existing test exercised, and that test's old assertion ("original
  record kept, unchanged") was asserting the R1 bug's behavior as correct: a passing test
  actively protecting the defect. Rewritten (`test_correct_batch_raises_no_op_when_only_flagged_record_fails`)
  to assert `CorrectionNoOpError` instead. (2) `evaluator.py` is structurally unable to reach
  the day's 90% coverage target without either violating the "never let client=None reach
  evaluate_batch in a test" rule or refactoring the untouched `__main__` CLI block — raised to
  Ruby mid-phase; she chose to accept ~89% and document the gap. (3) That same coverage
  exclusion is what let a real bug hide: a `/code-review` pass over the full phase diff found
  that `evaluator.py`'s own `__main__` block had never been updated for `evaluate_batch()`'s
  new return type — `uv run python -m src.evaluator` would have crashed with `AttributeError`,
  invisible to tests for the identical reason (3) names. (4) `RecordOutcome` (declared exactly
  as the plan specified) turned out to be dead code the moment its actual usage was traced
  through — a reminder that "built to spec" and "actually load-bearing" aren't the same claim.
- **Deferred:** `evaluator.py` coverage sits at 89%, not 90%. Two structurally excluded
  gaps, both pre-existing and untouched by this phase's logic changes: (a) the
  `if client is None: client = _create_client()` line inside `evaluate_batch` — untestable
  under the zero-API-calls policy without constructing a real client; (b) the
  `if __name__ == "__main__":` CLI block (~19 statements) — would need extraction into a
  testable function, an out-of-scope refactor Ruby declined for today. No committed
  follow-up item yet; worth naming explicitly in Day 2/3's plan if it recurs.
- **ADR candidate:** no — implements ADR-006 Decision 1 (run-scoped pipeline context) and
  Decision 4 (failure accounting, not silent pass-through) exactly as accepted; no new
  architectural decision surfaced.
