# Roadmap — v2 Canonical Run Rework

Five working days. Each day opens with `/plan-day` (Socratic Gate + validator) and closes with
`/phase-done` → `/defend` → `/day-done`. Requirements cited as R#; nothing here overrides
`docs/requirements.md` (frozen) or the ADRs.

## Day 1 — Fix the instrument (R1, R2; ADR-006 implementation)

- Finish R1 forensics: confirm the exact trigger of the baseline run's correction no-op (prime suspect:
  the swallowed-exception catch-all; evidence so far: 30/30 records byte-identical, no
  `v2_corrected` tags).
- Build `RunContext` + run-scoped output directories + API-call counter (ceiling 1,000).
- Replace the catch-all with failure accounting (typed per-record outcomes).
- Build `reporting.py` single writer + publish gate; remove `analysis.py`'s writer role.
- Regression tests: correction no-op invariant, shared-run_id invariant, publish-gate refusal.
- **Exit:** full test suite green, coverage ≥90% on new/changed modules, zero API spend
  (fixtures + cached data only).

## Day 2 — Scale the generator (R3)

- 5×3×10 matrix (150 records): distinct per-index scenario hints per cell.
- Near-duplicate guard: lexical-similarity check within each cell; flagged pairs regenerate
  with a stronger hint (bounded retries, counted against the ceiling).
- Dry-run at 1×1×10 (~10 mini calls + ~10 judge calls ≈ 20 calls) to validate hint diversity
  and the guard before committing the full batch.
- **Exit:** dry-run cell passes the duplicate guard; cost projection for Day 3 presented at
  `/plan-day` sign-off (projected canonical run: ~300 generation + ~40–60 correction mini
  calls, ~600 judge calls ≈ 950–960 total — inside the ceiling only because the stability
  check runs separately; see Day 3).

## Day 3 — The canonical run (R4, R6, R8)

- One full 4-stage run at 150 records under a single run_id; publish through the gate.
- Archive the baseline run's artifacts to `results/archive/run-2026-03-02/` with a one-line note (R4).
  The dated path is fixed by frozen R4 and stays — a path is provenance, not prose.
- Stability re-judge: ~50 records, `use_cache=False`, own run_id (~50 GPT-4o calls);
  per-mode flip rate into the label table (R6).
- `stats.py`: Wilson CIs on all failure rates + the headline reduction; >80% target evaluated
  plainly against the CI (R8).
- **Exit:** canonical artifacts published with run_id; reduction + CI computed; flip rate
  reported. This is the day API budget is actually spent — both runs itemized at `/plan-day`.

## Day 4 — Labeling & judge validation (R5, R7; ADR-007 implementation)

- `labeling.py`: long-format store, wide→long importer, blind Fable rater path (import-graph
  blinding test), adjudication flow.
- Ruby's sessions (hours calibrated from the v1 10-record session before plan approval):
  30 random-core records; adjudicate ~15 Fable pre-labels on the enriched subset;
  ~10 Goodhart labels on v2-corrected records (R7).
- Fable blind pass over all 150 + all v2-corrected (~150–300 Fable calls, token budget).
- Stats: κ + agreement vs human core, per-mode sensitivity/specificity vs adjudicated set,
  three-way agreement matrix, Goodhart comparison; zero-prevalence modes documented as
  undefined-κ with the base-rate note.
- **Exit:** every R5/R7 statistic computed from `labels.csv` alone.

## Day 5 — Tell the truth everywhere (R9, R10, R11)

- README rewrite from canonical-run numbers only: reduction + CI, stability finding, Goodhart
  finding; Known Gaps gains the κ base-rate paragraph and the model-assisted-labeling
  disclosure (R9).
- ADR hygiene (R10): verify/fix ADR-003's stale kappa line (current text already shows κ
  values — confirm nothing stale remains, close the item either way); amend ADR-006/007
  (Accepted 2026-08-09) with any deltas discovered during the build.
- Dashboard + tests consistency sweep (R11); full suite green; coverage gate.
- `/day-done` → PR; `/retro` when Ruby calls it.
- **Exit:** SC1–SC4 all demonstrably true; no artifact contradicts another.

## Standing constraints

- Model routing per CLAUDE.md (Fable designs, Opus plans/debugs, Sonnet implements; the Fable
  labeling pass is the documented exception).
- Stop gates: destructive ops, ADR changes, new dependencies, >1,000 calls/run, commits to main.
- Every published number carries the run_id that produced it.
