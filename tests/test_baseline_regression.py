"""Contract checks for retaining passing baseline tests."""
import pytest

from graph.measure import regressions


def _record(tests=None, *, lines=(1,), branches=()):
    return {
        "ok": True,
        "error": "",
        "tests": dict(tests) if tests is not None else {
            "tests.test_existing::test_baseline": "passed",
        },
        "coverage": {
            "lines_covered": len(lines),
            "branches_covered": len(branches),
            "executed_lines": list(lines),
            "executed_branches": [list(b) for b in branches],
        },
    }


@pytest.mark.parametrize(
    "outcome",
    [None, "failure", "error", "skipped"],
    ids=["missing", "failing", "error", "skipped"],
)
def test_rejects_missing_or_nonpassing_baseline_test_despite_coverage_gain(outcome):
    before = _record()
    after = _record(lines=(1, 2))
    if outcome is None:
        after["tests"].clear()
    else:
        after["tests"]["tests.test_existing::test_baseline"] = outcome

    # Isolate the identity/outcome guard even when the record claims the run is okay.
    assert regressions(before, after) == [
        "baseline test no longer passes: tests.test_existing::test_baseline"
    ]


def test_accepts_retained_baseline_test_with_extra_passing_test_and_line_gain():
    before = _record()
    after = _record(
        tests={
            "tests.test_existing::test_baseline": "passed",
            "tests.test_generated::test_new": "passed",
        },
        lines=(1, 2),
    )

    assert regressions(before, after) == []


def test_reports_only_regressed_baseline_tests_when_others_pass():
    before = _record(
        tests={
            "tests.test_existing::test_alpha": "passed",
            "tests.test_existing::test_beta": "passed",
            "tests.test_existing::test_gamma": "passed",
        }
    )
    after = _record(
        tests={
            "tests.test_existing::test_alpha": "passed",
            "tests.test_existing::test_beta": "failure",
            "tests.test_generated::test_new": "passed",
        },
        lines=(1, 2),
    )

    assert regressions(before, after) == [
        "baseline test no longer passes: tests.test_existing::test_beta",
        "baseline test no longer passes: tests.test_existing::test_gamma",
    ]


def test_baseline_regression_does_not_mask_coverage_problems():
    before = _record(lines=(1, 2), branches=((1, 2),))
    after = _record(tests={}, lines=(1,), branches=())

    assert regressions(before, after) == [
        "baseline test no longer passes: tests.test_existing::test_baseline",
        "lines no longer covered: [2]",
        "branches no longer covered: [(1, 2)]",
        "no line or branch coverage improvement",
    ]


@pytest.mark.xfail(
    strict=True,
    reason=(
        "graph.measure.regressions iterates before['tests'] in insertion order; "
        "transfer/CONTRACT.md requires test names in sorted order"
    ),
)
def test_reports_regressed_baseline_test_names_in_sorted_order():
    before = _record(
        tests={
            "tests.test_existing::test_zeta": "passed",
            "tests.test_existing::test_alpha": "passed",
        }
    )
    after = _record(tests={}, lines=(1, 2))

    assert regressions(before, after) == [
        "baseline test no longer passes: tests.test_existing::test_alpha",
        "baseline test no longer passes: tests.test_existing::test_zeta",
    ]


def test_rejects_failed_candidate_run_before_comparing_coverage():
    before = {"tests": {"tests.test_existing::test_baseline": "passed"}}
    after = {"ok": False, "error": "baseline test failed"}

    assert regressions(before, after) == ["baseline test failed"]
