# P1 Requirements — v2 (Rework)

**Project:** ai-synthetic-data-generator · **Owner:** Ruby
**Status:** DRAFT — freeze at `/kickoff` with commit `docs: freeze requirements v2`
**Lineage:** Notion original ([Mini_Project_1_Requirements](https://app.notion.com/p/335db630640a811f88f5d0d8a960bbf1)) → PRD v1 as-built (`docs/PRD.md`, Feb 2026) → this v2 rework (Jul 2026)

**Why this rework exists.** The repo's two results artifacts contradict each other: `results/metrics.json` reports 36 → 0 failures (100% reduction, claimed in the README); the newer `results/correction_comparison.json` reports 36 → 12 → 8 → 8 (77.8%, all `target_met: false`). In the newer run, `v2_corrected` is identical to `v2_generated` per mode, meaning the final correction stage almost certainly never executed against live data. v2 fixes the instrument, re-runs once at scale, and reports whatever that run produces, with uncertainty attached. The fence is scale + statistics + documentation integrity. No new features.

---

## 1. Original requirement (baseline, unchanged reference)

Generate 20 synthetic Home DIY Repair Q&A pairs from 5 category templates (random selection per sample), 7-field JSON schema enforced via Instructor. Validate structurally (Pydantic). Label 6 failure modes (`incomplete_answer`, `safety_violations`, `unrealistic_tools`, `overcomplicated_solution`, `missing_context`, `poor_quality_tips`): manually label 20 OR LLM auto-label. Analyze via heatmap + correlations. Stretch: second-pass correction of failed examples. **Success criterion: correction reduces failure rate by >80%.**

## 2. Customization changelog (original → v1 as-built → v2 rework)

| # | Area | Original spec | v1 as-built | v2 rework | Rationale |
|---|------|--------------|-------------|-----------|-----------|
| 1 | Volume & design | 20 records, random template selection | 30 records, crossed 5×3×2 matrix | **150 records, crossed 5×3×10** | Per-cell interpretability: n=30 per category, n=50 per difficulty, 900 evals per stage. Crossed design (kept from v1) beats random selection for attributing failures to categories. |
| 2 | Variant diversity | n/a | Single generic "variation hint" for index > 0 | **Distinct per-index scenario hints + near-duplicate check** | 10 variants per cell only count as 10 samples if they differ. Near-duplicates inflate n without adding information (pseudo-replication). |
| 3 | Labeling | Manually label 20 OR LLM auto-label | Dual: manual 10 + LLM all 30 | **Human ground truth + Fable assistance: Ruby labels 30 random; Fable pre-labels ~15 judge-flagged enriched records and Ruby adjudicates each (disclosed); Fable additionally labels all 150 as an independent cross-family rater** | The human stays the only rater not made of the thing being audited, so the kappa-vs-human claim survives. Assistance cuts human hours exactly where enrichment forces extra labels; anchoring risk disclosed. The full-coverage Claude rater adds a three-way agreement matrix (human, GPT-4o, Claude) at machine cost. |
| 4 | Judge validation stats | None required | Raw agreement 81.7% + κ=0.201 | **+ Wilson CIs, per-mode sensitivity/specificity vs human ground truth, κ, three-way agreement, base-rate note** | Raw agreement is inflated when one class dominates. κ undefined at zero prevalence is a property of the domain and judge, documented rather than hidden. |
| 5 | Judge reliability | Not addressed | Single judge pass, stability assumed | **Stability check: re-judge ~50 records once, report per-mode label flip rate** | Quantifies the judge's noise floor. Explains mechanically why two historical runs could disagree, and defines the smallest run-to-run delta that means anything. |
| 6 | Correction | Stretch goal: second-pass prompt | Both strategies: individual correction + template v2 | **Unchanged, plus: root-cause the v2-correction no-op; regression test proving the stage runs on live data** | Newest artifact shows the v2 correction stage changed nothing (identical per-mode fingerprint). Fix the instrument before the canonical run, or the run is burned reproducing a wiring bug. |
| 7 | Correction validity | Not addressed | Judge-only re-evaluation | **Goodhart check: ~10 human labels on v2-corrected records (primary) + Fable labels all v2-corrected (cross-family backup)** | Correction optimizes against the judge, and the judge was validated on v1 failures only. Human labels on post-correction data answer "are the gains judge-gaming?" directly; the Claude pass extends coverage at machine cost. |
| 8 | Metrics reporting | None specified | Two artifacts from separate runs; they disagree | **Single writer emits both artifacts from one canonical run with shared `run_id`; prior results archived to `results/archive/`, not deleted** | The process fix, not just the number fix: two files that can never disagree again. Archiving preserves the honesty arc; git history is not a display surface. |
| 9 | Success criterion | >80% reduction | README claims 100% (stale run) | **Unchanged: >80%. Report point estimate + 95% CI; state met/not-met plainly** | The target is not softened. A reframed target reads as goalpost-moving; an honestly reported miss with error bars does not. |
| 10 | ADRs | Not required | 5 ADRs; ADR-003 topic ≠ PRD's plan; stale "kappa not computed" line | **Fix stale line in ADR-003; add ADR-006 (canonical run + single-writer metrics); no renumbering** | Decision logs are append-only; renumbering breaks the immutability that makes them credible. The numbering deviation is documented here instead. |
| 11 | v2 template location | n/a | Runtime-built in `corrector.py` (PRD said `templates.py`) | **Unchanged, documented as intentional deviation** | v2 templates derived at runtime from measured failure patterns is the better design. A file-move refactor adds risk and zero evidence value. |

## 3. v2 requirements (build contract)

- **R1 — Root cause.** Diagnose why `v2_corrected` equals `v2_generated` in `correction_comparison.json` (candidates: stage wiring, stale cache hit, re-judge reusing v2 labels). Fix, and add a regression test that fails if a correction stage returns its input unchanged while flagged failures exist.
- **R2 — Single-writer metrics.** `metrics.json` and `correction_comparison.json` emitted by one code path from one run; both carry the same `run_id` and `generated_at`. Test asserts the shared-run invariant.
- **R3 — Scale.** 150 records: 5 categories × 3 difficulties × 10 variants. Distinct per-index scenario hints; automated near-duplicate check (lexical similarity guard) on each cell.
- **R4 — Canonical run.** One full 4-stage run (v1 → corrected → v2 → v2-corrected) at 150 records. Every number in README/dashboard traces to this run's `run_id`. Prior results moved to `results/archive/run-2026-03-02/` with a one-line note.
- **R5 — Labels.** Three layers. (a) Ruby labels 30 random records: raw agreement + Cohen's κ vs the judge, comparable to v1's n=10 result. (b) Fable pre-labels ~15 judge-flagged records enriched toward rare modes; Ruby adjudicates every label; per-mode sensitivity/specificity computed against the adjudicated set; assistance disclosed in README (anchoring risk named). (c) Fable independently labels all 150, blind to judge and human labels; three-way agreement matrix reported. Zero-prevalence modes: κ documented as undefined, with the base-rate explanation.
- **R6 — Judge stability.** Re-judge ~50 records once with identical prompts; report per-mode label flip rate as the judge's noise floor.
- **R7 — Goodhart check.** Ruby labels ~10 v2-corrected records (primary evidence); Fable labels all v2-corrected records blind (cross-family extension). Report judge-vs-human and judge-vs-Claude agreement on post-correction data.
- **R8 — Statistics.** Wilson 95% CIs on all failure rates; CI on the headline reduction. Target evaluation (>80%) stated plainly against the CI.
- **R9 — README rewrite.** From canonical-run numbers only. Results section includes: reduction with CI, judge stability finding, Goodhart check finding. Known Gaps includes the κ base-rate paragraph and the model-assisted-labeling disclosure (anchoring risk on the enriched subset).
- **R10 — ADR hygiene.** Fix ADR-003's stale kappa line. Write ADR-006 (canonical run + single-writer metrics) and ADR-007 (model-assisted + cross-family reference labeling, extending ADR-005's human-anchor design; assistance and anchoring risk documented). No renumbering.
- **R11 — Consistency sweep.** Streamlit dashboard and tests updated to the new artifacts; coverage ≥90% on changed modules; full suite green.

## 4. Success criteria

- **SC1:** One canonical run exists; all published numbers trace to its `run_id`.
- **SC2:** Failure-rate reduction reported with 95% CI; >80% target evaluated honestly (met or not).
- **SC3:** Judge validation published: agreement + κ vs human (random core), per-mode sensitivity/specificity (adjudicated enriched set), three-way agreement matrix, flip rate.
- **SC4:** README, dashboard, ADRs, and tests are mutually consistent; no artifact contradicts another.

## 5. Fence (out of scope, no debate during build)

Drift monitoring, human-in-the-loop review UI, new failure modes, new domains, any second judge inside the correction loop (the Claude reference rater is validation-side only and never feeds correction), Streamlit Cloud deployment, `templates.py` refactor, ADR renumbering, any schema change. README Known Gaps continues to list the first two as gaps by design.

## 6. Standing deviations (documented, not fixed)

- First-attempt success rate untracked (Instructor does not expose retry counts without hooks; PRD set no target).
- ADR numbering deviates from PRD's plan (ADR-003 = judge calibration, ADR-005 = dual labeling).
- v2 templates live in `corrector.py`, not `templates.py`.

## 7. Budgets

- **API:** est. 600–800 GPT-4o judge calls + ~400 GPT-4o-mini generation/correction calls ≈ low single-digit dollars. Guard: 1,000-call ceiling per run (CLAUDE.md Specializations).
- **Reference labeling:** ~150–300 Claude (Fable) labeling calls, run from Claude Code; token budget, no OpenAI spend. Deliberate exception to "Sonnet executes" routing, per owner decision.
- **Human:** ~40 fully labeled records (30 random + 10 Goodhart) + ~15 adjudications of Fable pre-labels ≈ 250–270 binary judgments. Calibrate total hours from the v1 10-record session before approving the day plan.
