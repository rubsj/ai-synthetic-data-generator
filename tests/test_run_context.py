"""Tests for src/run_context.py — RunContext, the API-call ceiling, and the
failure-accounting result types (CorrectionStageResult, EvaluationStageResult).
"""

from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

from src.run_context import (
    CallCeilingExceeded,
    CorrectionStageResult,
    EvaluationStageResult,
    RunContext,
)
from src.schemas import DIYRepairRecord, FailureLabel, GeneratedRecord, JudgeResult

_FAILURE_MODES = [
    "incomplete_answer",
    "safety_violations",
    "unrealistic_tools",
    "overcomplicated_solution",
    "missing_context",
    "poor_quality_tips",
]


def _make_generated_record(trace_id: str = "r1") -> GeneratedRecord:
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


def _make_judge_result(trace_id: str = "r1") -> JudgeResult:
    labels = [FailureLabel(mode=m, label=0, reason=f"{m} passed") for m in _FAILURE_MODES]
    return JudgeResult(trace_id=trace_id, labels=labels, overall_quality_score=4)


# ===========================================================================
# RunContext construction
# ===========================================================================


class TestRunContextConstruction:
    def test_requires_generator_and_judge_model(self) -> None:
        with pytest.raises(ValidationError):
            RunContext()

    def test_run_id_matches_date_plus_short_uuid_format(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        assert re.match(r"^\d{4}-\d{2}-\d{2}-[0-9a-f]{8}$", ctx.run_id)

    def test_run_id_is_unique_per_instance(self) -> None:
        a = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        b = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        assert a.run_id != b.run_id

    def test_started_at_is_iso_format(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        # Should not raise — a valid ISO 8601 datetime string.
        from datetime import datetime
        datetime.fromisoformat(ctx.started_at)

    def test_run_dir_is_under_results_runs_run_id(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        parts = ctx.run_dir.parts
        assert parts[-1] == ctx.run_id
        assert parts[-2] == "runs"
        assert parts[-3] == "results"

    def test_api_calls_starts_at_zero(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        assert ctx.api_calls == 0

    def test_stage_ledger_starts_empty(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        assert ctx.stage_ledger == {}


# ===========================================================================
# record_call — the 1,000-call ceiling
# ===========================================================================


class TestRecordCall:
    def test_record_call_increments_by_one_by_default(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        ctx.record_call()
        assert ctx.api_calls == 1

    def test_record_call_increments_by_n(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        ctx.record_call(5)
        assert ctx.api_calls == 5

    def test_record_call_1000th_call_succeeds(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        ctx.api_calls = 999
        ctx.record_call()
        assert ctx.api_calls == 1000

    def test_record_call_1001st_call_raises(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        ctx.api_calls = 1000
        with pytest.raises(CallCeilingExceeded):
            ctx.record_call()

    def test_record_call_does_not_increment_when_it_raises(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        ctx.api_calls = 1000
        with pytest.raises(CallCeilingExceeded):
            ctx.record_call()
        assert ctx.api_calls == 1000


# ===========================================================================
# record_stage — the ledger
# ===========================================================================


class TestRecordStage:
    def test_record_stage_stores_result_by_name(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        ctx.record_stage("correction", {"corrected": 3, "failed": 2})
        assert ctx.stage_ledger["correction"] == {"corrected": 3, "failed": 2}

    def test_record_stage_overwrites_same_name(self) -> None:
        ctx = RunContext(generator_model="gpt-4o-mini", judge_model="gpt-4o")
        ctx.record_stage("correction", {"corrected": 1})
        ctx.record_stage("correction", {"corrected": 2})
        assert ctx.stage_ledger["correction"] == {"corrected": 2}


# ===========================================================================
# CorrectionStageResult — outcome counts + changed_count (item 2.2)
# ===========================================================================


class TestCorrectionStageResultOutcomes:
    def test_correction_stage_result_outcome_counts_default_to_zero(self) -> None:
        result = CorrectionStageResult(records=[])
        assert result.corrected == 0
        assert result.clean == 0
        assert result.failed == 0
        assert result.skipped == 0

    def test_correction_stage_result_outcome_changed_count_equals_corrected(self) -> None:
        records = [_make_generated_record(f"r{i}") for i in range(3)]
        result = CorrectionStageResult(records=records, corrected=2, clean=1)
        assert result.changed_count == 2

    def test_correction_stage_result_outcome_total_equals_records_length(self) -> None:
        records = [_make_generated_record(f"r{i}") for i in range(4)]
        result = CorrectionStageResult(records=records, corrected=1, clean=1, failed=2)
        assert result.total == 4

    def test_correction_stage_result_outcome_all_clean_has_zero_changed_count(self) -> None:
        """Edge case: an all-clean batch yields changed_count == 0 without
        that being treated as a no-op — nothing was flagged, so nothing
        should have changed."""
        records = [_make_generated_record(f"r{i}") for i in range(3)]
        result = CorrectionStageResult(records=records, clean=3)
        assert result.changed_count == 0
        assert result.failed == 0


# ===========================================================================
# EvaluationStageResult — accounts for failures instead of dropping them (2.2)
# ===========================================================================


class TestEvaluationStageResultOutcomes:
    def test_evaluation_stage_result_outcome_total_accounts_for_failures(self) -> None:
        records = [_make_judge_result(f"r{i}") for i in range(3)]
        result = EvaluationStageResult(records=records, failed=2)
        assert result.total == 5
        assert len(result.records) == 3

    def test_evaluation_stage_result_outcome_total_with_no_failures(self) -> None:
        records = [_make_judge_result(f"r{i}") for i in range(5)]
        result = EvaluationStageResult(records=records)
        assert result.total == 5
        assert result.failed == 0
