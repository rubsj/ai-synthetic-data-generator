"""Red-first invariant tests for R1 (day-1-plan.md Phase 1, items 1.2-1.5).

R1 forensics (session-notes/day1.md) found the baseline run's correction stage
produced no output: 30/30 v2_corrected records byte-identical to their inputs,
0 tagged v2_corrected. The prime suspect is the catch-all at corrector.py:245,
which turns "this record's correction call failed" into "nothing to do here" —
identical in effect to a silent no-op. evaluator.py:244-245 has the matching
catch-all for judge calls, which drops failed evaluations from the returned
list while callers keep dividing by the original record count.

These four tests pin the current buggy behavior (1.2, which must PASS today)
and encode the invariants the Phase 2 fix must satisfy (1.3-1.5, which must
FAIL today). No OpenAI API calls: every client is a MagicMock stub, and every
test patches the relevant _CACHE_DIR to tmp_path so a populated data/cache/
can never mask the stub.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.corrector import correct_batch
from src.evaluator import evaluate_batch
from src.schemas import DIYRepairRecord, FailureLabel, GeneratedRecord, JudgeResult

_FAILURE_MODES = [
    "incomplete_answer",
    "safety_violations",
    "unrealistic_tools",
    "overcomplicated_solution",
    "missing_context",
    "poor_quality_tips",
]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_generated_record(trace_id: str = "r1") -> GeneratedRecord:
    """Build a minimal valid GeneratedRecord for testing."""
    record = DIYRepairRecord(
        question="How do I fix a leaking kitchen faucet?",
        answer=(
            "First, turn off the water supply valve under the sink. "
            "Then remove the faucet handle by unscrewing the decorative cap. "
            "Replace the worn cartridge with a new one from the hardware store."
        ),
        equipment_problem="Leaking single-handle kitchen faucet",
        tools_required=["adjustable wrench", "plumber tape"],
        steps=[
            "Turn off the water supply valve under the sink",
            "Remove the faucet handle by unscrewing the cap",
        ],
        safety_info="Always turn off water supply before starting",
        tips="Take a photo before disassembly for reference",
    )
    return GeneratedRecord(
        trace_id=trace_id,
        category="plumbing_repair",
        difficulty="beginner",
        template_version="v1",
        generation_timestamp="2026-02-08T22:00:00Z",
        model_used="gpt-4o-mini",
        prompt_hash="abc123",
        record=record,
    )


def _make_judge_dict(trace_id: str = "r1", failing_modes: list[str] | None = None) -> dict:
    """Build a JudgeResult-shaped dict — the raw format correct_batch consumes."""
    failing = set(failing_modes or [])
    labels = [
        {
            "mode": m,
            "label": 1 if m in failing else 0,
            "reason": f"{m} flagged" if m in failing else f"{m} passed",
        }
        for m in _FAILURE_MODES
    ]
    return {"trace_id": trace_id, "labels": labels, "overall_quality_score": 3}


def _make_judge_result(trace_id: str = "r1", failing_modes: list[str] | None = None) -> JudgeResult:
    """Build a JudgeResult object — what evaluate_batch's client returns."""
    failing = set(failing_modes or [])
    labels = [
        FailureLabel(
            mode=m,
            label=1 if m in failing else 0,
            reason=f"{m} flagged" if m in failing else f"{m} passed",
        )
        for m in _FAILURE_MODES
    ]
    return JudgeResult(trace_id=trace_id, labels=labels, overall_quality_score=3)


# ===========================================================================
# 1.2 — pins the current bug (must PASS today; deleted in 2.5)
# ===========================================================================


class TestCurrentCatchallNoOp:
    """Documents the baseline run's failure signature: a client that raises
    on every call reproduces "30/30 byte-identical, 0 tagged corrected" —
    because the catch-all at corrector.py:245 appends the original record
    instead of surfacing the failure."""

    def test_current_catchall_reproduces_no_op(self, tmp_path: Path) -> None:
        records = [_make_generated_record(f"r{i}") for i in range(5)]
        judge = [_make_judge_dict(f"r{i}", ["incomplete_answer"]) for i in range(5)]

        client = MagicMock()
        client.chat.completions.create.side_effect = RuntimeError("simulated LLM outage")

        with patch("src.corrector._CACHE_DIR", tmp_path):
            result = correct_batch(records, judge, client=client, use_cache=False)

        assert len(result) == 5
        for original, produced in zip(records, result):
            assert produced.record == original.record
            assert produced.template_version == "v1"  # never re-tagged


# ===========================================================================
# 1.3 — invariant: flagged failures + nothing changed => raise
# ===========================================================================


class TestRaisesWhenNoRecordChanged:
    """CorrectionNoOpError does not exist yet (added in 2.3) — imported inside
    the test body so today's red is scoped to this test, not a collection
    error that would block 1.2/1.4/1.5 from running."""

    def test_raises_when_no_record_changed(self, tmp_path: Path) -> None:
        from src.corrector import CorrectionNoOpError

        records = [_make_generated_record(f"r{i}") for i in range(3)]
        judge = [_make_judge_dict(f"r{i}", ["incomplete_answer"]) for i in range(3)]

        client = MagicMock()
        client.chat.completions.create.side_effect = RuntimeError("simulated LLM outage")

        with patch("src.corrector._CACHE_DIR", tmp_path):
            with pytest.raises(CorrectionNoOpError):
                correct_batch(records, judge, client=client, use_cache=False)


# ===========================================================================
# 1.4 — invariant: per-record outcomes are reported, not collapsed
# ===========================================================================


class TestReportsPerRecordOutcomes:
    """correct_batch must return a CorrectionStageResult with per-outcome
    counts, not a bare list. Today it returns a list, so `.corrected` /
    `.failed` attribute access fails — red for the right reason."""

    def test_reports_per_record_outcomes(self, tmp_path: Path) -> None:
        records = [_make_generated_record(f"r{i}") for i in range(5)]
        judge = [_make_judge_dict(f"r{i}", ["incomplete_answer"]) for i in range(5)]

        client = MagicMock()
        call_count = [0]

        def side_effect(**kwargs):
            call_count[0] += 1
            if call_count[0] in (2, 4):
                raise RuntimeError("simulated LLM failure")
            return records[0].record

        client.chat.completions.create.side_effect = side_effect

        with patch("src.corrector._CACHE_DIR", tmp_path):
            result = correct_batch(records, judge, client=client, use_cache=False)

        assert result.corrected == 3
        assert result.failed == 2


# ===========================================================================
# 1.5 — invariant: evaluate_batch accounts for every record, not just survivors
# ===========================================================================


class TestEvaluateBatchAccountsForFailures:
    """Today evaluate_batch's catch-all (evaluator.py:244-245) drops failed
    evaluations from the returned list while callers keep dividing by the
    original record count — an understated failure rate. Fixed in 2.4."""

    def test_evaluate_batch_accounts_for_failures(self, tmp_path: Path) -> None:
        records = [_make_generated_record(f"r{i}") for i in range(5)]

        client = MagicMock()
        call_count = [0]

        def side_effect(**kwargs):
            call_count[0] += 1
            if call_count[0] in (2, 4):
                raise RuntimeError("simulated judge failure")
            return _make_judge_result("placeholder")

        client.chat.completions.create.side_effect = side_effect

        with patch("src.evaluator._CACHE_DIR", tmp_path):
            result = evaluate_batch(records, client, use_cache=False)

        assert result.total == 5
        assert result.failed == 2
        assert len(result.records) == 3
