# ADR-007: Model-Assisted + Cross-Family Reference Labeling

**Date:** 2026-08-09
**Status:** Accepted (Ruby, 2026-08-09)
**Project:** P1: Synthetic Data, Home DIY Repair — v2 rework
**Category:** Evaluation
**Requirements:** R5, R7, R8; extends ADR-005's human-anchor design

## Context

ADR-005 validated the GPT-4o judge against 10 human-labeled records (60 comparisons,
κ=0.201 overall). At v2 scale (150 records × 6 modes × 4 stages), full human labeling is
infeasible (~3,600 judgments), but 60 comparisons is too thin to claim the judge is
validated — especially per-mode, where rare modes had zero prevalence and undefined κ.

R5/R7 introduce four label sources: the GPT-4o judge, Ruby (ground truth), Fable
pre-labels that Ruby adjudicates (enriched subset), and Fable as an independent blind rater
across all 150. That is four raters, multiple subsets, two blinding regimes, and repeated
measures (the R6 stability re-judge is the same judge rating the same records twice). The
per-rater wide-CSV pattern from v1 (`manual_labels.csv`, `llm_labels*.csv`) makes every
cross-rater statistic a bespoke multi-file join, and stores provenance (who, when, blind?)
in filenames.

## Decision

**1. Long-format label store.** One append-only table per run,
`results/runs/<run_id>/labels.csv`, one row per (record, mode, rater) judgment:

```
run_id, trace_id, stage, mode, label, rater_id, rater_kind,
blind, replicate, labeled_at, source_file
```

`rater_kind ∈ {judge, human, claude_blind, claude_adjudicated}`. `replicate` distinguishes
the R6 stability re-judge (judge rater, replicate=2, cache bypassed per ADR-006).
`stage ∈ {v1, v1_corrected, v2, v2_corrected}`.

**2. Human input stays wide.** Ruby labels in a wide CSV grid (one row per record, one
column per mode — the comfortable format). A small importer melts it into the long table,
stamping provenance. Same importer path for adjudication: Fable's pre-labels are written as
`claude_adjudicated` rows only *after* Ruby confirms or overrides each one; Fable's raw
pre-labels are kept in the run directory for the anchoring-risk disclosure but never enter
the label table as ground truth.

**3. Blinding enforced by code path, not discipline.** The blind Claude rater runs from a
module whose inputs are record content only — it provably never loads judge labels, human
labels, or the metrics artifacts. Its rows carry `blind=true`. The assisted path
(pre-labeling judge-flagged records) is inherently unblind and is marked `blind=false`;
it exists to save Ruby hours on the enriched subset, and the README discloses the anchoring
risk (R9). The Claude reference rater is validation-side only — it never feeds the
correction loop (frozen fence).

**4. Statistics read one table.** Agreement, Cohen's κ, Wilson CIs, per-mode
sensitivity/specificity vs adjudicated ground truth, the three-way agreement matrix
(human / GPT-4o / Claude), and the stability flip rate are all groupbys/pivots over
`labels.csv`. Zero-prevalence modes report κ as undefined with the base-rate explanation
(R5) rather than a fabricated number.

**5. Sampling design.** (a) Random core: 30 records sampled with a fixed, recorded seed,
stratified across the 5×3 matrix — Ruby labels all 6 modes. (b) Enriched subset: ~15
judge-flagged records oversampling rare modes (`safety_violations`, `unrealistic_tools`,
`overcomplicated_solution`, `missing_context`) — sensitivity/specificity only, computed
against the adjudicated set, never pooled with the random core for prevalence estimates.
(c) Goodhart set (R7): ~10 v2-corrected records, sampled blind to their judge labels.

## Principles

- **Ground truth must be independent of the thing it audits.** The human is the only rater
  not made of the system under test; every design choice protects that. Fable assistance is
  allowed exactly where it cannot silently become ground truth: pre-labels require per-item
  human adjudication, and the unassisted random core still exists as the clean comparison.
  Parallel: code review — a reviewer may read the author's self-review notes (adjudication),
  but sign-off is theirs, and the audit trail records what they saw.
- **Enrichment buys per-mode signal at the price of biased prevalence — keep the ledgers
  separate.** Oversampling flagged records is the only affordable way to get nonzero counts
  on rare modes, but rates computed on an enriched sample are meaningless. Sensitivity and
  specificity are conditional on true class, so they survive enrichment; prevalence does not.
  Parallel: oversampling the minority class to evaluate a fraud classifier — fine for
  recall/precision, invalid for base rates.
- **Two LLMs agreeing is corroboration, not truth.** ADR-005 rejected LLM-vs-LLM as a
  ground-truth substitute; that still holds. The cross-family rater's value is triangulation:
  where GPT-4o and Claude disagree, scrutiny goes; where both disagree with the human, the
  judge prompt is suspect. Parallel: two compilers warning on the same line doesn't make the
  code wrong, but it tells you where to look.
- **Normalize the data, denormalize the interface.** Long format for computation and
  provenance; wide format at the human boundary. Parallel: a normalized DB table with a
  spreadsheet-shaped entry form in front of it.

## Alternatives Considered

**One wide CSV per rater (v1 pattern extended).** Familiar, human-readable. But four raters ×
four stages × replicates means provenance-in-filenames and N-way joins for every statistic;
blinding is unauditable. Rejected (Ruby's call, 2026-08-09).

**Fable labels everything, human spot-checks.** Cheapest human hours. But it demotes the only
independent rater to a sampler of an LLM's opinions — the kappa-vs-human claim dies. Rejected.

**Second human rater instead of Claude.** Best science (true inter-human κ). No second human
is available; out of budget and scope. The cross-family rater is the honest affordable proxy,
reported as such.

## Validation plan

- Importer round-trip test: wide grid → long table → wide grid is lossless, provenance stamped.
- Blinding test: the blind-rater module's import graph contains no label/metrics readers
  (asserted by test), and its rows all carry `blind=true`.
- Stats tests: κ, Wilson CI, sensitivity/specificity, three-way matrix, and flip rate computed
  from a synthetic fixture with hand-computed expected values; zero-prevalence fixture yields
  "undefined" not a number.
- Enrichment guard test: prevalence/rate functions raise if fed enriched-subset rows.

## Consequences

Ruby's total labeling load: ~40 fully labeled records + ~15 adjudications ≈ 250–270 binary
judgments (hours calibrated from the v1 session before day-plan approval). The Claude rater
adds ~150–300 Fable calls from Claude Code — token budget, no OpenAI spend, a documented
exception to "Sonnet implements" routing. The three-way matrix becomes a headline README
figure. The anchoring-risk disclosure is mandatory README content (R9); omitting it would
convert assistance into contamination. ADR-005 remains accurate for v1 and is extended, not
superseded.
