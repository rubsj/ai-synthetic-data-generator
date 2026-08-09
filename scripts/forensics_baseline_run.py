"""R1 forensics: characterise the baseline run's correction no-op.

Reads only committed artifacts from the baseline run (the as-built project's
final pipeline execution). Makes no API calls and writes nothing.

The question this answers: `results/correction_comparison.json` reports
`v2_corrected` identical to `v2_generated` (8 failures, 77.8%). Either the
correction stage did nothing, or the re-judge returned stale verdicts for
content that had genuinely changed. These are distinguishable on disk.

Three checks:

  A. Record content — are the v2_corrected records byte-identical to their
     v2 inputs? Identical content means the correction stage produced nothing.
  B. Stage tags — `correct_batch()` stamps `template_version="v2_corrected"`
     on every record it actually corrects (corrector.py, `version_tag`).
     A record still tagged "v2" was never rewritten.
  C. Judge verdicts — are the label vectors identical between the two stages?

Interpretation, stated before running so the result cannot be rationalised
after the fact:

  A-identical AND B-zero-tags  -> the correction stage is the culprit. Judge
      behaviour is then irrelevant: identical verdicts on identical content is
      a content-keyed cache working correctly, not a defect.
  A-differs AND C-identical    -> the re-judge is the culprit: stale verdicts
      on changed content.

Run: uv run python scripts/forensics_baseline_run.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent

_V2_RECORDS = _PROJECT_ROOT / "data" / "generated" / "batch_v2.json"
_V2_CORRECTED_RECORDS = _PROJECT_ROOT / "data" / "corrected" / "v2_corrected_records.json"
_V2_LABELS = _PROJECT_ROOT / "data" / "labels" / "llm_labels_v2.json"
_V2_CORRECTED_LABELS = _PROJECT_ROOT / "data" / "labels" / "llm_labels_v2_corrected.json"

_CORRECTED_TAG = "v2_corrected"


def _load(path: Path) -> list[dict]:
    if not path.exists():
        sys.exit(f"FATAL: missing baseline artifact {path.relative_to(_PROJECT_ROOT)}")
    return json.loads(path.read_text())


def _label_vector(judge_result: dict) -> list[tuple[str, int]]:
    """Ordered (mode, label) pairs — comparable across stages."""
    return sorted((lb["mode"], lb["label"]) for lb in judge_result["labels"])


def main() -> int:
    v2 = _load(_V2_RECORDS)
    v2c = _load(_V2_CORRECTED_RECORDS)
    labels_v2 = _load(_V2_LABELS)
    labels_v2c = _load(_V2_CORRECTED_LABELS)

    if len(v2) != len(v2c):
        sys.exit(f"FATAL: record counts differ ({len(v2)} vs {len(v2c)}) — pairing invalid")

    # Pair by trace_id: correct_batch preserves it via model_copy, so it is the
    # stable join key even though the files happen to be in the same order.
    v2_by_id = {r["trace_id"]: r for r in v2}
    paired = [(v2_by_id[c["trace_id"]], c) for c in v2c if c["trace_id"] in v2_by_id]
    if len(paired) != len(v2c):
        sys.exit(f"FATAL: only {len(paired)}/{len(v2c)} records paired by trace_id")

    total = len(paired)

    # A — record content
    identical_content = sum(1 for orig, corr in paired if orig["record"] == corr["record"])

    # B — stage tags
    tagged_corrected = sum(1 for _, corr in paired if corr["template_version"] == _CORRECTED_TAG)

    # C — judge verdicts
    lv2 = {j["trace_id"]: _label_vector(j) for j in labels_v2}
    lv2c = {j["trace_id"]: _label_vector(j) for j in labels_v2c}
    shared = lv2.keys() & lv2c.keys()
    identical_labels = sum(1 for tid in shared if lv2[tid] == lv2c[tid])

    print("R1 forensics — baseline run, v2 -> v2_corrected")
    print("=" * 58)
    print(f"A. records with byte-identical content : {identical_content}/{total}")
    print(f"B. records tagged '{_CORRECTED_TAG}'     : {tagged_corrected}/{total}")
    print(f"C. identical judge label vectors       : {identical_labels}/{len(shared)}")
    print("=" * 58)

    content_unchanged = identical_content == total
    nothing_tagged = tagged_corrected == 0

    if content_unchanged and nothing_tagged:
        print("VERDICT: correction stage produced no output.")
        print("  Every record passed through unchanged and none carries the")
        print("  corrected tag, so no record was ever rewritten.")
        print("  The re-judge is exonerated: the judge cache is keyed on a hash")
        print("  of record content (evaluator.py, _judge_cache_key), so identical")
        print("  content necessarily yields identical verdicts. That is the cache")
        print("  behaving correctly, not a defect.")
        print("  Prime suspect: the catch-all at corrector.py:245, which logs a")
        print("  failed correction and appends the original record — converting")
        print("  'this stage failed' into 'this stage had nothing to do'.")
        return 0

    if not content_unchanged and identical_labels == len(shared):
        print("VERDICT: re-judge returned stale verdicts for changed content.")
        print("  Correction did run, so the cache or the label wiring is at fault.")
        return 0

    print("VERDICT: mixed signature — neither hypothesis holds cleanly.")
    print("  Inspect the per-record breakdown before drawing conclusions.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
