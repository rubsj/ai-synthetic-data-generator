# P1: Synthetic Home DIY Repair Data — LLM generation, Pydantic validation, quality evaluation

<!-- HARD CAP: 150 lines. Any addition over 10 lines goes into docs/ or a skill; a pointer goes
     here. The doc-engineer audits this at /day-done and /retro. -->

## Stack

- **Runtime**: Python ≥3.14, uv
- **Core**: Pydantic v2, Instructor (structured LLM outputs), OpenAI (GPT-4o-mini generation, GPT-4o evaluation)
- **Data & Viz**: pandas, scikit-learn, matplotlib, seaborn
- **App & Demo**: Streamlit
- **Test & Lint**: pytest, pytest-cov, ruff
- **Run**: `uv run python -m src.generator` · **Test**: `uv run pytest tests/ -x` · **Lint**: `ruff check .`

## Non-negotiables

1. The workflow is atelier's (see `.claude/` - version in `.claude/ATELIER_VERSION`). Daily
   loop: `/plan-day` → execute → `/phase-done` → `/defend` → `/day-done`.
2. Plan-file authority: `docs/plans/day-N-plan.md` on disk beats any version in context. Re-read
   before executing.
3. Model routing: Fable designs (/architect, major ADRs; Opus fallback), Opus plans and debugs,
   Sonnet implements. No exceptions under time pressure.
4. Stop gates require Ruby's explicit approval: destructive ops, ADR changes, new dependencies,
   >API-call ceiling (see Specializations), any commit to main.
5. Coverage ≥90% on new modules. Hard gate.
6. Ruby writes journal entries and handover notes; Claude redlines only. Claude Code never
   drafts them.
7. ADR conflicts amend the ADR first - never bypass silently.

## Pointer map

| Need | File |
|---|---|
| What we're building | `docs/requirements.md` (frozen; changes via commit only) |
| System design | `docs/architecture/overview.md` |
| Why decisions were made | `docs/adr/ADR-*.md` |
| Day-by-day scope | `docs/roadmap.md` |
| Today's plan | `docs/plans/day-N-plan.md` |
| What happened each phase | `docs/session-notes/dayN.md` |
| Continuity between sessions | `docs/handover/dayN.md` |

## Specializations

- **API-call ceiling per run**: 1,000 calls. Multi-stage pipelines (generate → validate → evaluate → correct) must budget across all stages and report run_id in every output artifact.
- **Published numbers are canonical only with run_id**: Any metric, pass rate, or chart posted to results/ must cite the exact API run that produced it. Correction experiments retrace prior runs; do not republish old results under new run_id.
- **Correction stage is a full rewrite or a bug**: If a correction stage returns its input unchanged and only flags failures, it is a reporting error, not a valid result. Corrections must either fix records or be skipped; incomplete fixes are incomplete work.
- **ADR location**: all ADRs, existing and new, live in `docs/adr/` — never `docs/decisions/`. /architect and mid-build ADR work file there.
