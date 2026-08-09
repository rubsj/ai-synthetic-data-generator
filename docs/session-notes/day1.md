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

### Remaining in Phase 1 (for the Sonnet session)

- 1.2 red test — raising stub reproduces the no-op, `use_cache=False`
- 1.3 red test — `CorrectionNoOpError`, imported inside the test body
- 1.4 red test — per-record outcomes `corrected=3, failed=2`
- 1.5 red test — `evaluate_batch` accounts for 5 records, not 3
