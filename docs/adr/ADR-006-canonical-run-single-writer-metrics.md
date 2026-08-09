# ADR-006: Canonical Run Identity + Single-Writer Metrics

**Date:** 2026-08-09
**Status:** Accepted (Ruby, 2026-08-09)
**Project:** P1: Synthetic Data, Home DIY Repair — v2 rework
**Category:** Architecture / Reliability
**Requirements:** R1, R2, R4, R6 (partially), CLAUDE.md Specializations ("run_id in every artifact", "correction stage is a full rewrite or a bug")

## Context

The repo's two results artifacts contradict each other: `results/metrics.json` claims a 36 → 0
failure pipeline (100% reduction); `results/correction_comparison.json`, written by the baseline
run (the as-built project's final pipeline execution), reports
36 → 12 → 8 → 8 with `v2_corrected` identical to `v2_generated`.

Forensics on the disk artifacts (2026-08-09, no API calls):

- All 30 records in `data/corrected/v2_corrected_records.json` are **byte-identical** to
  `data/generated/batch_v2.json`, and all 30 still carry `template_version: "v2"` — none has
  the `"v2_corrected"` tag that `correct_batch()` stamps when it actually corrects a record.
  The correction stage passed every record through unchanged.
- The re-judge is innocent: the judge cache is content-keyed (`_judge_cache_key` hashes the
  full record JSON; its docstring falsely claims trace_id is included). Identical content
  honestly produced identical labels.
- Primary suspect mechanism: `correct_batch()`'s `except (ValidationError, Exception)`
  catch-all, which logs and appends the *original* record. All six correction calls could fail
  for any environmental reason and the run would still "succeed" and write artifacts.
  (Exact trigger to be confirmed by Day-1 forensics; the regression test below pins the class
  of bug regardless of trigger.)
- The contradiction mechanism: `metrics.json` is written by `analysis.py` from whatever label
  CSVs exist at *its* run time; `correction_comparison.json` is written by `corrector.py` from
  in-memory results. Two writers, two moments, two answers. The 100% number came from label
  files that a later run overwrote.

Three defects: no run identity, two derivation paths for the same fact, silent degradation.

## Decision

**1. Run-scoped pipeline context.** A `RunContext` is created once per pipeline invocation:
`run_id` (short UUID + UTC date), start timestamp, generator/judge model ids, an API-call
counter (enforcing the 1,000-call ceiling), and a stage ledger. It is threaded explicitly
through every stage — no globals.

**2. Run-scoped outputs.** Every stage writes only under `results/runs/<run_id>/`
(records, labels, stage results, manifest). Nothing under `results/` root is written by
stages. `data/cache/` remains global (content-keyed, run-independent by design).

**3. Single-writer reporting.** One reporting module is the only code allowed to produce
`metrics.json` and `correction_comparison.json`. It derives both from the run's in-memory
stage results (one snapshot) — never by re-reading mutable label files. Both artifacts embed
`run_id` and `generated_at` from the RunContext. A test asserts the shared-run invariant (R2).

**4. Failure accounting, not silent pass-through.** Each stage returns a typed result with
per-record outcomes: `corrected / clean / failed` (correction), `evaluated / failed`
(judging). The catch-all `except` is removed; per-record errors are captured as values in the
stage result. The run always completes and persists what it has.

**5. Publish gate.** A separate publish step copies the two artifacts from
`results/runs/<run_id>/` to `results/` (the canonical location the README and dashboard read).
Publish **refuses** if any stage has `failed > 0`, or if the correction invariant is violated:
*flagged failures exist ∧ output identical to input → hard error* (the R1 regression test,
also enforced at runtime). Prior results move to `results/archive/run-2026-03-02/` with a
one-line note; git history is not a display surface (R4).

**6. Judge stability runs bypass the cache.** Because the judge cache is content-keyed, a
cached re-judge would measure a flip rate of exactly 0 by construction. The R6 stability check
runs with `use_cache=False` and records a replicate index in its provenance. It executes under
its own `run_id` (it measures the judge, not the pipeline), keeping the canonical run within
the 1,000-call ceiling.

## Principles

- **One fact, one derivation, one snapshot.** Two artifacts derived independently from mutable
  shared state *will* eventually disagree, and when they do you can't tell which is right —
  the defect is the architecture that permits disagreement, not whichever writer erred.
  Java/TS parallel: computing an invoice total in both the service layer and a SQL view;
  the fix is a single materialized view, not reconciliation code.
- **Errors are values, not log lines.** A swallowed exception converts "the stage failed" into
  "the stage reported success with wrong data" — strictly worse. Returning outcomes on a typed
  result forces downstream code (the publish gate) to look at them. Parallel: an empty
  `catch {}` block versus a `Result<T, E>` the compiler makes you unwrap.
- **Separate compute from publish.** A run may be partial, broken, or experimental; *canonical*
  is a status conferred by a gate, not by whichever run wrote the file last. Parallel:
  CI artifacts vs a release — you don't ship whatever the last build produced.
- **Instruments get calibrated outside the measurement.** The stability check exists to measure
  the judge's noise floor; any caching inside that loop measures the cache instead. Parallel:
  you don't benchmark a function by timing its memoized wrapper.

## Alternatives Considered

**Stamp-and-verify (keep both writers, assert matching run_id).** Cheaper; detects divergence
instead of preventing it. Also contradicts frozen R2 ("emitted by one code path"), which would
require a requirement amendment. Rejected.

**SQLite provenance store.** Full lineage tracking for runs, artifacts, labels. Strongest
guarantees, but overengineered for 150 records and adds nothing demoable that run-scoped
directories don't. Rejected.

**Fail-fast abort on first stage error.** Simplest invariant, and the cache makes re-runs
cheap. But one transient failure at record 149 of 150 discards a nearly complete run and
burns budget; failure accounting keeps partial progress *and* keeps the canonical set clean
via the publish gate. Rejected in favor of accounting + gate (Ruby's call, 2026-08-09).

## Validation plan

- Regression test (R1): a correction stage given flagged failures that returns input unchanged
  raises; test fixture reproduces the baseline run's shape (identical content, `v2` tags intact).
- Shared-run test (R2): both published artifacts carry identical `run_id`/`generated_at`.
- Publish-gate test: a run with `failed > 0` cannot publish; a clean run can.
- Stability-path test: the stability entry point provably bypasses `_load_judge_cache`.
- Day-3 canonical run (R4) exercises the whole path at n=150 within the call ceiling.

## Consequences

Every stage signature changes to accept `RunContext` — roughly a day of refactor before new
science happens, paid once. Artifacts become append-only per run; disk usage grows per run
(acceptable at this scale). The dashboard and README read only published canonical artifacts,
so they can no longer observe half-written state. The baseline run's numbers remain visible in
`results/archive/`, preserving the honesty arc. ADR-004's claimed 100% reduction is
superseded by whatever the canonical run reports (with CIs, per R8); ADR-004 is not rewritten
— decision logs are append-only, and this ADR is the correction of record.
