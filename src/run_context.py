"""Run-scoped pipeline context and failure-accounting result types (ADR-006).

RunContext is created once per pipeline invocation and threaded explicitly
through stages that need it (reporting.py, Phase 3) — never a global. It owns
run identity, the 1,000-call API ceiling (CLAUDE.md Specializations), and a
ledger of what each stage did.

CorrectionStageResult and EvaluationStageResult replace silent catch-all
pass-through with typed per-record outcome accounting (ADR-006 Decision 4):
a swallowed exception turns "the stage failed" into "the stage reported
success with wrong data" — these types force the failure to be a value a
caller has to look at, not a log line.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from src.schemas import GeneratedRecord, JudgeResult

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_RESULTS_DIR = _PROJECT_ROOT / "results"
_API_CALL_CEILING = 1000


class CallCeilingExceeded(RuntimeError):
    """Raised by RunContext.record_call() past the 1,000-call ceiling."""


def _new_run_id() -> str:
    """UTC date + short uuid, e.g. '2026-08-10-a3f9c1e2'."""
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"{date}-{uuid.uuid4().hex[:8]}"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class RunContext(BaseModel):
    """Run-scoped state threaded through pipeline stages (ADR-006 Decision 1).

    One instance per pipeline invocation. `run_dir` is the only place a run's
    stages are allowed to write (ADR-006 Decision 2) — `results/` root is
    reserved for the publish gate (Phase 3).
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    run_id: str = Field(default_factory=_new_run_id)
    started_at: str = Field(default_factory=_now_iso)
    generator_model: str
    judge_model: str
    api_calls: int = 0
    stage_ledger: dict[str, object] = Field(default_factory=dict)

    @property
    def run_dir(self) -> Path:
        return _RESULTS_DIR / "runs" / self.run_id

    def record_call(self, n: int = 1) -> None:
        """Increment the API-call counter; raise past the 1,000-call ceiling."""
        if self.api_calls + n > _API_CALL_CEILING:
            raise CallCeilingExceeded(
                f"Run {self.run_id} would exceed the {_API_CALL_CEILING}-call "
                f"ceiling: {self.api_calls} + {n} > {_API_CALL_CEILING}"
            )
        self.api_calls += n

    def record_stage(self, stage_name: str, result: object) -> None:
        """Log a stage's result in the run's ledger, keyed by stage name."""
        self.stage_ledger[stage_name] = result


# ---------------------------------------------------------------------------
# Failure-accounting result types (ADR-006 Decision 4)
# ---------------------------------------------------------------------------


class CorrectionStageResult(BaseModel):
    """Per-record outcome accounting for a correct_batch() run.

    `records` holds the output batch — corrected records replace originals,
    clean/failed/skipped records pass through unchanged. `changed_count` is
    the count that matters for the no-op invariant: flagged failures with
    zero records actually changed means the stage silently did nothing.
    """

    records: list[GeneratedRecord]
    corrected: int = 0
    clean: int = 0
    failed: int = 0
    skipped: int = 0

    @property
    def changed_count(self) -> int:
        return self.corrected

    @property
    def total(self) -> int:
        """Records this stage processed. NOTE: unlike EvaluationStageResult,
        `records` here always holds one entry per input record — corrected,
        clean, failed, and skipped ones alike — so `total` and `len(records)`
        coincide. Don't assume the same holds for EvaluationStageResult."""
        return len(self.records)


class EvaluationStageResult(BaseModel):
    """Per-record outcome accounting for an evaluate_batch() run.

    `records` holds only the JudgeResults that succeeded — a failed judge
    call is counted in `failed`, not silently dropped from the total the
    way the old catch-all did (which understated the failure rate because
    callers kept dividing by the original record count).
    """

    records: list[JudgeResult]
    failed: int = 0

    @property
    def total(self) -> int:
        """Records this stage processed. NOTE: unlike CorrectionStageResult,
        `records` here holds only the successes — a failed evaluation has no
        JudgeResult to hold — so `total` is `len(records) + failed`, not
        `len(records)` alone. Same property name, different formula: don't
        assume `len(result.records) == result.total` across both types."""
        return len(self.records) + self.failed
