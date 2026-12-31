"""Contract checks for retaining passing baseline tests."""
import copy

import pytest

from graph.measure import regressions


@pytest.mark.parametrize("outcome", [None, "failure"], ids=["missing", "failing"])
def test_rejects_missing_or_nonpassing_baseline_test_despite_coverage_gain(outcome):
    before = {
        "ok": True,
        "error": "",
        "tests": {"tests.test_existing::test_baseline": "passed"},
        "coverage": {
            "lines_covered": 1,
            "branches_covered": 0,
            "executed_lines": [1],
            "executed_branches": [],
        },
    }
    after = copy.deepcopy(before)
    after["coverage"].update(lines_covered=2, executed_lines=[1, 2])
    if outcome is None:
        after["tests"].clear()
    else:
        after["tests"]["tests.test_existing::test_baseline"] = outcome

    # Isolate the identity/outcome guard even when the record claims the run is okay.
    assert regressions(before, after) == [
        "baseline test no longer passes: tests.test_existing::test_baseline"
    ]


def test_rejects_failed_candidate_run_before_comparing_coverage():
    before = {"tests": {"tests.test_existing::test_baseline": "passed"}}
    after = {"ok": False, "error": "baseline test failed"}

    assert regressions(before, after) == ["baseline test failed"]
