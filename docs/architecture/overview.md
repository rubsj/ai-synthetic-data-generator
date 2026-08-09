# System Architecture — v2 (Canonical Run Rework)

One-liner: a 4-stage synthetic-data pipeline (generate → judge → correct → re-judge) whose
every published number traces to a single canonical run, with a three-rater labeling system
validating the LLM judge. See `docs/requirements.md` (frozen v2) and ADR-001…ADR-007.

## Component map

| Component | Module(s) | Owns | Status |
|---|---|---|---|
| Schemas / contracts | `src/schemas.py` | `DIYRepairRecord`, `GeneratedRecord`, `FailureLabel`, `JudgeResult` (Literal types, flat — ADR-002) | Existing, unchanged (fence: no schema change) |
| Run identity | `src/run_context.py` (new) | `RunContext`: run_id, call counter (1,000 ceiling), stage ledger, run directory | New (ADR-006) |
| Generation | `src/generator.py`, `src/templates.py` | v1 templates, 5×3×10 matrix, per-index scenario hints, near-duplicate guard | Modified (R3) |
| Judge | `src/evaluator.py` | GPT-4o judge (ADR-003 prompt), content-keyed cache, stability re-judge (cache-bypassing, ADR-006 §6) | Modified (R6) |
| Correction | `src/corrector.py` | Strategy A (individual fix), Strategy B (v2 templates, runtime-built — standing deviation), failure accounting | Modified (R1, ADR-006 §4) |
| Labeling | `src/labeling.py` (new) | Long-format label store, wide→long importer, blind Claude-rater path, adjudication flow | New (ADR-007) |
| Statistics | `src/stats.py` (new) | Wilson CIs, κ, sensitivity/specificity, three-way matrix, flip rate | New (R8) |
| Reporting (single writer) | `src/reporting.py` (new) | Derives `metrics.json` + `correction_comparison.json` from one in-memory snapshot; publish gate | New (ADR-006 §3, §5) |
| Analysis / viz | `src/analysis.py` | Heatmaps, correlations, charts — reads published artifacts only; **loses** its `metrics.json` writer role | Modified (writer removed) |
| Demo | `streamlit_app.py` | Dashboard over published canonical artifacts | Modified (R11) |

## Data flow

```mermaid
flowchart TD
    subgraph RUN["results/runs/<run_id>/  (RunContext-scoped)"]
        G1[Generate v1<br/>150 records] --> J1[Judge v1]
        J1 --> CA[Correct v1<br/>failure accounting]
        CA --> J2[Judge v1_corrected]
        J1 -- failure patterns --> TB[Build v2 templates<br/>runtime, in corrector]
        TB --> G2[Generate v2<br/>150 records]
        G2 --> J3[Judge v2]
        J3 --> CB[Correct v2<br/>failure accounting]
        CB --> J4[Judge v2_corrected]
        J1 & J2 & J3 & J4 --> SNAP[(In-memory<br/>stage snapshot)]
        SNAP --> REP[reporting.py<br/>single writer]
        REP --> M1[metrics.json]
        REP --> M2[correction_comparison.json]
    end

    subgraph LBL["Labeling (ADR-007)"]
        RUBY[Ruby: wide CSV<br/>30 random + 10 Goodhart] --> IMP[importer]
        FAB1[Fable pre-labels ~15 flagged] --> ADJ[Ruby adjudicates] --> IMP
        FAB2[Fable blind rater: all 150<br/>content-only code path] --> IMP
        IMP --> LT[(labels.csv<br/>long format)]
        LT --> ST[stats.py<br/>κ, CIs, sens/spec,<br/>3-way matrix, flip rate]
        ST --> SNAP
    end

    STAB[Stability re-judge ~50<br/>use_cache=False, own run_id] --> LT

    M1 & M2 --> GATE{Publish gate<br/>failed == 0 ∧<br/>correction invariant}
    GATE -- pass --> PUB[results/ canonical<br/>stamped run_id]
    GATE -- fail --> QUAR[run stays in results/runs/<br/>never canonical]
    PUB --> APP[README + Streamlit]
    OLD[baseline run results] --> ARCH[results/archive/run-2026-03-02/]
```

### Detailed call sequences

The flowchart above is the system at data-flow zoom. Call-level detail — what each stage
receives, what it returns, and where a check fires — lives one file per flow in
`docs/architecture/diagrams/`:

| Diagram | Answers |
|---|---|
| `run-context-flow.mermaid` | How `RunContext` is threaded as an explicit argument through every stage, and how the call ledger accumulates against the 1,000-call ceiling (ADR-006 §1, §2, §4) |
| `labeling-import-flow.mermaid` | How four raters reach one long-format `labels.csv`, which paths are blind, and where the enrichment guard blocks prevalence math (ADR-007) |
| `publish-gate-flow.mermaid` | Every condition between "a run finished" and "a run is canonical", including the baseline run's bug shape as an explicit hard error (ADR-006 §3, §5) |

## Ownership rules (the load-bearing invariants)

1. **Stages write only inside their run directory.** `results/` root is written exclusively
   by the publish step; `data/cache/` is global and content-keyed (run-independent).
2. **`reporting.py` is the only writer of the two metrics artifacts** — both derived from one
   in-memory snapshot, both stamped with the same `run_id`/`generated_at` (R2 test-enforced).
3. **A correction stage returns typed outcomes** (`corrected/clean/failed` per record); the
   runtime invariant *flagged failures ∧ unchanged output → error* is enforced in-stage and
   re-checked at the publish gate (R1).
4. **The stability re-judge never touches the judge cache** and runs under its own run_id
   (ADR-006 §6) — the canonical run stays within the 1,000-call ceiling.
5. **The blind Claude rater reads record content only** — no judge labels, no human labels,
   no metrics (ADR-007 §3, import-graph-tested). Validation-side only; never feeds correction.
6. **Human ground truth enters via the importer**; enriched-subset rows are excluded from any
   prevalence computation (ADR-007 §5).

## Failure-mode notes (design lens 3)

- LLM call fails after retries → recorded as `failed` outcome; run completes, publish refuses.
- Run interrupted mid-stage → content-keyed caches make re-running the same run cheap;
  the half-written run directory is inert (never canonical) rather than corrupting `results/`.
- Cost spike → RunContext call counter hard-stops at the 1,000-call ceiling.
- Judge drift between stages → flip-rate measurement (R6) bounds interpretable deltas.

## Deliberately deferred

Drift monitoring, review UI, new domains/modes, second judge in the correction loop,
deployment, `templates.py` refactor, schema changes — all fenced in requirements §5.
