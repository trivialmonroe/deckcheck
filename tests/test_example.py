"""The worked example must exercise both passing and deliberately failing checks."""

from __future__ import annotations

from deckcheck.pipeline import build, validate_target
from tests.conftest import EXAMPLE


def test_example_build_shows_pass_and_fail(tmp_path):
    result = build(EXAMPLE, out_dir=tmp_path)
    assert result.pptx_path is not None
    assert result.pptx_path.exists()
    by_status: dict[str, set[str]] = {"pass": set(), "warn": set(), "fail": set()}
    for finding in result.findings:
        by_status[finding.status].add(finding.check_id)

    for check_id in (
        "PROSE-LLM",
        "PROSE-LENGTH",
        "PROSE-SLOP",
        "STRUCT-TITLE",
        "STRUCT-ONE",
        "NUM-SOURCE",
        "CLAIM-COVERAGE",
        "WWHTBT-KILLER",
        "LEDGER-ORPHAN",
        "BENCH-RANGE",
        "PRIOR-DRIFT",
        "BRIDGE-SUM",
        "PCT-SUM",
        "WWHTBT-BASE",
        "PAYBACK",
        "TABLE-SCHEMA",
        "SOURCE-MISMATCH",
        "SOURCE-STALE",
        "SOURCE-UNBOUND",
        "DEC-OUTCOME",
        "DEC-IMPLICATION",
        "PREMORTEM-GAP",
        "CHART-TYPE",
        "CHART-CONSISTENCY",
        "CHART-SORT",
        "CHART-AXIS",
    ):
        assert check_id in by_status["fail"], check_id

    for check_id in (
        "PROSE-SLOP",
        "STRUCT-TITLE",
        "STRUCT-ONE",
        "NUM-SOURCE",
        "BENCH-RANGE",
        "PRIOR-DRIFT",
        "BRIDGE-SUM",
        "BRIDGE-CHART",
        "PCT-SUM",
        "TABLE-SCHEMA",
        "SENS-TORNADO",
        "SENS-MONTECARLO",
        "MODEL-LINK",
        "UNCITED-CONSTANT",
        "CLAIM-COVERAGE",
        "LAYOUT-OK",
        "SOURCE-MATCH",
        "DEC-LEAD",
        "DEC-ASK",
        "PREMORTEM-SLIDE",
        "CHART-LABEL",
    ):
        assert check_id in by_status["pass"], check_id

    for check_id in ("PROSE-VAGUE", "PROSE-PASSIVE", "PROSE-PROSELINT", "BENCH-STALE", "STRUCT-MECE", "BENCH-MISSING"):
        assert check_id in by_status["warn"], check_id

    assert result.report.status == "fail"
    assert result.report.prose_score < 60
    details = result.report.details
    assert details["tornado"][0]["input"] == "cts"
    assert details["break_even"]["solve_for"] == "takeup"
    assert details["payback_years"] > 6

    validated = validate_target(EXAMPLE)
    assert any(item.check_id == "BENCH-RANGE" and item.status == "fail" for item in validated.findings)
    assert validated.pptx_path is None
