# Day 1 Plan — Fix the Instrument

> **Plan-file authority:** `docs/plans/day-1-plan.md` on disk beats any version in context.
> Re-read before executing.

**Day:** 1 of 5 · **Scope:** `docs/roadmap.md` Day 1 — "Fix the instrument", delivered in full
**Requirements:** R1 and R2 primary, plus ADR-006 §1/§2/§4/§5 foundation work that serves R4 and
R8 — the roadmap's Day 1 bullet list is the authoritative scope; see "Requirement scope" below
**ADR:** ADR-006 (Accepted 2026-08-09)
**Branch:** `day-1` · **API spend:** zero — no live LLM calls today, stub clients only
**Socratic Gate:** cleared 2026-08-09 (4 questions; gaps closed on forensics counterfactual,
failure-accounting consumer, and detection-vs-prevention)
**Validator:** v1 returned NOT READY (F1/F2/F3). This is v2 with all three fixed — see
"Validator response" at the bottom.

## Goal

Make the correction pipeline incapable of the baseline run's failure: a run that silently corrects
nothing yet publishes confident artifacts. Nothing new is measured today — today is the
instrument repair that Day 3's canonical run depends on.

**Terminology:** "the baseline run" means the as-built project's final pipeline execution, the one
that produced the contradicting artifacts (`docs/requirements.md` §Lineage: "PRD v1 as-built").
It is distinct from "the `v1_original` stage", which is a stage *inside* any run. Where a
filesystem path records when that run happened — `results/archive/run-2026-03-02/`, fixed by
frozen R4 — the date stays, because a path is provenance, not prose.

---

## Phase 1 — Forensics & red invariant tests

Encode the invariants as failing tests before any production code changes. Red first: these
must fail for the *right reason* today.

| # | Item | File / target | Proof |
|---|---|---|---|
| 1.1 | Forensics script confirming the baseline run's signature: 30/30 `v2_corrected` records byte-identical to `batch_v2.json`, 0 records tagged `v2_corrected`, judge label vectors identical. Output pasted into session notes as R1 evidence. | `scripts/forensics_baseline_run.py` (new) | `uv run python scripts/forensics_baseline_run.py` prints the three counts; exits 0 |
| 1.2 | Confirm the trigger: stub client whose `create()` raises ⇒ current `correct_batch()` returns all inputs unchanged. **Must pass `use_cache=False`** — `correct_record` consults the correction cache at `corrector.py:161-165` and `data/cache/` is populated, so a cache hit would mask the stub. | `tests/test_correction_invariant.py::test_current_catchall_reproduces_no_op` | `uv run pytest tests/test_correction_invariant.py -k catchall -x` **passes today** (documents the bug; deleted in 2.5) |
| 1.3 | Invariant test: flagged failures present + no record changed ⇒ raises `CorrectionNoOpError`. **Import the error inside the test body**, not at module top, so today's red is a clean assertion failure rather than a collection error. | `tests/test_correction_invariant.py::test_raises_when_no_record_changed` | `uv run pytest tests/test_correction_invariant.py -k no_record_changed -x` **fails today** |
| 1.4 | Outcome test: stub fails 2 of 5 records ⇒ stage result reports `corrected=3, failed=2`. | `tests/test_correction_invariant.py::test_reports_per_record_outcomes` | `uv run pytest tests/test_correction_invariant.py -k outcomes -x` **fails today** |
| 1.5 | Judge-drop test: stub fails 2 of 5 evaluations ⇒ result must account for 5 records, not silently return 3. Today `evaluate_batch` drops them (`evaluator.py:234-235`) while callers keep dividing by the original count — an **understated failure rate**. | `tests/test_correction_invariant.py::test_evaluate_batch_accounts_for_failures` | `uv run pytest tests/test_correction_invariant.py -k evaluate_batch -x` **fails today** |
| 1.6 | Fix the false docstring claiming the judge cache key includes `trace_id` (it hashes system prompt + category/difficulty/record JSON only). This doc bug is what makes "stale cache" a plausible-sounding wrong answer. | `src/evaluator.py:113–114` | `uv run pytest tests/test_evaluator.py -x` still green |

**Edge cases for 1.3/1.4:** a batch where *every* record is clean must **not** raise — unchanged
output is correct there; a record with no matching judge result (`judge_by_id.get()` ⇒ `None`)
counts as `skipped`, not `failed`.

**Phase boundary:** `/phase-done`. 1.3/1.4/1.5 red, 1.2 green, suite otherwise green.

---

## Phase 2 — RunContext & failure accounting

| # | Item | File / target | Proof |
|---|---|---|---|
| 2.1 | `RunContext`: `run_id` (UTC date + short uuid), `started_at`, `generator_model`, `judge_model`, `run_dir` property (`results/runs/<run_id>/`), `api_calls` counter, `record_call()` raising `CallCeilingExceeded` past 1,000, `stage_ledger`. | `src/run_context.py` (new) | `uv run pytest tests/test_run_context.py -x` |
| 2.2 | Control-plane models: `RecordOutcome` (Literal `corrected/clean/failed/skipped`), `CorrectionStageResult`, `EvaluationStageResult` (both: records + per-outcome counts + `changed_count`). In `run_context.py`, **not** `schemas.py` — the frozen fence bars data-schema changes; these are control plane. | `src/run_context.py` | `uv run pytest tests/test_run_context.py -k outcome -x` |
| 2.3 | `correct_batch()` returns `CorrectionStageResult`; delete the catch-all at `corrector.py:245`; per-record errors become `failed` outcomes; raise `CorrectionNoOpError` when flagged failures exist and `changed_count == 0`. | `src/corrector.py:184–254` | 1.3, 1.4 **green** |
| 2.4 | `evaluate_batch()` returns `EvaluationStageResult`; delete the catch-all at `evaluator.py:234`; failed evaluations recorded as `failed` outcomes rather than dropped from the list. Fixes the silent denominator bug. | `src/evaluator.py:207–238` | 1.5 **green** |
| 2.5 | Delete `test_current_catchall_reproduces_no_op` (1.2) — its bug no longer exists. Update `run_full_pipeline()` call sites for both new return types: `correct_batch` at `corrector.py:665`/`:698`, `evaluate_batch` at `:670`/`:688`/`:705`. | `src/corrector.py:624–740` | `uv run pytest tests/test_corrector.py -x` |
| 2.6 | Update existing tests for the new signatures (47 in `tests/test_corrector.py`, 43 in `tests/test_evaluator.py` — expect a handful touching the two batch functions). | `tests/test_corrector.py`, `tests/test_evaluator.py` | `uv run pytest tests/ -x` full suite green |

**Edge cases:** ceiling boundary (call 1,000 succeeds, 1,001 raises); an all-clean stage yields
`changed_count == 0` **without** raising, because nothing was flagged.

**Phase boundary:** `/phase-done`. Full suite green; R1 satisfied.

---

## Phase 3 — Single-writer reporting & publish gate

| # | Item | File / target | Proof |
|---|---|---|---|
| 3.1 | `build_report(snapshot, ctx)` derives **both** artifact dicts from one in-memory snapshot; both carry the same `run_id`/`generated_at` from the RunContext. Absorbs the derivation in `corrector.build_comparison_metrics()` (`:553`). | `src/reporting.py` (new) — `build_report()` | `uv run pytest tests/test_reporting.py -k shared_run -x` |
| 3.2 | **Make `compute_metrics()` pure.** It currently reads `agreement_report.json` (`analysis.py:469-473`) and `results/correction_comparison.json` (`analysis.py:475-487`) off disk. Left as-is, calling it from `reporting.py` would derive `metrics.json` partly from a stale file — reproducing the two-writer bug *inside* the single writer. Both reads become injected parameters supplied from the snapshot. | `src/analysis.py:428–512` — `compute_metrics()` | `uv run pytest tests/test_analysis.py -k compute_metrics_is_pure -x`; test monkeypatches `Path.read_text` to raise and asserts `compute_metrics` still returns |
| 3.3 | `write_run_artifacts(ctx, report)` writes both artifacts under `results/runs/<run_id>/` and nothing to `results/` root. | `src/reporting.py` | `uv run pytest tests/test_reporting.py -k writes_only_run_dir -x` |
| 3.4 | `publish(run_dir)` gate: refuses when any stage reports `failed > 0` **or** the correction invariant is violated; on pass copies both artifacts to `results/`. Raises `PublishRefused` naming the reason. | `src/reporting.py` — `publish()`, `PublishRefused` | `uv run pytest tests/test_reporting.py -k publish -x` |
| 3.5 | **Remove every other writer of the two artifacts.** (a) `analysis.run_full_analysis()` write at `analysis.py:557–559`; (b) `run_full_pipeline()` stage-8 write at `corrector.py:719–723`, rewired to `write_run_artifacts()` + `publish()`, including the `build_comparison_metrics` call at `:715` that 3.1 absorbs. | `src/analysis.py:515–560`, `src/corrector.py:713–723` | `uv run pytest tests/test_reporting.py -k sole_writer -x` (see below) |
| 3.6 | Architecture test making the invariant enforceable, not aspirational: scan `src/*.py`, assert no module other than `reporting.py` contains a write to `metrics.json` or `correction_comparison.json`. Also documents the existing cross-stage *read* at `corrector.py:347` (`build_v2_templates` reads `metrics.json`), which stays legal today. | `tests/test_reporting.py::test_reporting_is_sole_writer` | `uv run pytest tests/test_reporting.py -k sole_writer -x` |

**Edge cases:** publishing into a `results/` that still holds the baseline run's files must **not**
silently overwrite — today publish refuses when the destination exists and no archive has run
(archiving is Day 3, R4); a run directory missing either artifact fails the gate.

**Phase boundary:** `/phase-done` → `/defend` → `/day-done`.

---

## Coverage map — roadmap Day 1 deliverables → phase

| Roadmap deliverable | Phase | Requirement |
|---|---|---|
| Finish R1 forensics; confirm the no-op trigger | 1.1, 1.2 | R1 |
| `RunContext` + API-call counter (ceiling 1,000) | 2.1 | ADR-006 §1 |
| Run-scoped output directories | 2.1 (`run_dir`), 3.3 | ADR-006 §2 — **partial, see deferral** |
| Replace catch-all with failure accounting — correction | 2.2, 2.3 | ADR-006 §4 |
| Replace catch-all with failure accounting — judging | 2.2, 2.4 | ADR-006 §4 |
| `reporting.py` single writer + publish gate | 3.1, 3.3, 3.4 | R2, ADR-006 §3/§5 |
| Remove `analysis.py` + `run_full_pipeline` writer roles | 3.2, 3.5, 3.6 | ADR-006 §3 |
| Regression tests: no-op, shared-run_id, gate refusal, sole writer | 1.3, 1.4, 1.5, 3.1, 3.4, 3.6 | R1, R2 |
| Suite green + coverage ≥90% on new/changed modules | day exit | CLAUDE.md §5 |

### Explicit deferral (not silent)

**Threading `run_dir` through the record and label save functions moves to Day 2.** Today
`RunContext` owns the run directory and `reporting.py` writes into it, but
`save_generated_records()` (`generator.py:327`), `save_llm_labels()` (`evaluator.py:245`) and
`save_llm_labels_json()` (`evaluator.py:286`) still write to fixed `data/` paths. Reason: Day 2
rewrites the generator for the 5×3×10 matrix, and rerouting those writers today means touching
the same functions twice.

**Consequence stated plainly:** ADR-006's invariant "stages write only inside their run
directory" is *not* fully true at end of Day 1. It **is** true for the two reporting artifacts —
the files that caused the contradiction — because 3.5 removes both stray writers.
**Day 2's plan must carry this as its first item, covering `evaluator.py` as well as
`generator.py`** — the roadmap's Day 2 entry currently names only generator scale-up.

## Requirement scope — audited, not assumed

**This plan's scope is the roadmap's Day 1 bullet list, delivered in full** — not the narrower
set {R1, R2}. Those two are the primary requirements, but three roadmap items map to ADR-006
sections that serve *later* requirements, and they are named here rather than absorbed silently:

| Item | Requirement | Note |
|---|---|---|
| 1.1, 1.2, 1.6 | R1 | Diagnose the no-op; kill the stale-cache decoy |
| 1.3, 1.4, 2.2, 2.3, 2.5, 2.6 | R1 | R1's regression test verbatim, plus the fix it tests |
| 3.1, 3.2, 3.3, 3.5, 3.6 | R2 | Single code path, shared `run_id`, sole writer |
| 2.1 — `run_id` field | R2 | R2 requires both artifacts carry the same `run_id` |
| **2.1 — API-call counter** | **none** | CLAUDE.md Specializations (1,000-call ceiling), no numbered R |
| **1.5, 2.4 — evaluator accounting** | **none** | ADR-006 §4; protects R4 and R8 from an understated failure rate |
| **3.4 — publish gate** | **R4** | ADR-006 §5; R4's "every number traces to this run's `run_id`" |

**Why the three exceptions stay:** each is a precondition for Day 3's canonical run, and Day 3
must be a *measuring* day, not a building day. The evaluator one is not optional — a dropped
judge call currently removes failures from the numerator while the denominator holds, biasing
results toward "the correction worked."

**If you want Day 1 strictly R1+R2:** drop 1.5, 2.4, and 3.4 and add them to Day 2. Cost: Day 2
absorbs three items on top of its generator scale-up, and the evaluator bug stays live one more
day. Not recommended, but it is your call and reversible either way.

## Stop gates (Ruby's explicit approval required)

- Any new dependency. **None expected today.** Wilson CIs on Day 3 may need `scipy` — decided then.
- Any commit to `main` (pre-commit hook blocks it; work on `day-1`, merge by PR).
- Any change to an ADR. If a phase contradicts ADR-006, stop and amend the ADR first.
- Destructive ops. Today touches nothing in `results/` root or `data/` — the baseline run's artifacts
  stay where they are until Day 3's archive step.
- Exceeding the API-call ceiling. Trivially satisfied: **today's budget is zero calls.**

## Day exit criteria

1. `uv run pytest tests/ -x` fully green (198 existing + new).
2. `uv run pytest --cov=src.run_context --cov=src.reporting --cov=src.corrector --cov=src.evaluator --cov-report=term-missing` ≥90% on those modules.
3. `ruff check .` clean.
4. R1 root cause documented with evidence in `docs/session-notes/day1.md`.
5. Zero OpenAI API calls (verifiable: no new files in `data/cache/`).

## Validator response (v1 → v2 changes)

- **F1 — `run_full_pipeline` was a second writer of `correction_comparison.json`.** Confirmed at
  `corrector.py:719–723`; v1 left it in place, which would have made the day's headline claim
  false. Now item 3.5(b), with the orphaned `:715` call handled.
- **F2 — the evaluator's identical catch-all was untouched.** Confirmed at `evaluator.py:234`.
  Scoped **into** Day 1 rather than deferred (items 1.5, 2.4): dropped evaluations shrink the
  numerator while callers keep the original denominator, understating the failure rate — an
  unacceptable input to Day 3.
- **F3 — `compute_metrics()` is not pure.** Confirmed: disk reads at `analysis.py:469–487`,
  including of `correction_comparison.json` itself. Now item 3.2.
- **Proof fixes.** v1's greps would have matched docstrings and the new writer itself; replaced
  with the architecture test in 3.6. 1.2 now pins `use_cache=False`; 1.3 imports in-test for a
  clean red.
- Citations, red-first logic, deferral honesty, zero-spend, and fence compliance all passed v1
  and are unchanged.
