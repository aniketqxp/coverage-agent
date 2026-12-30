from measure import regressions


def test_identical_measurements_have_no_improvement():
    before = {"ok": True, "error": "", "tests": {"test_existing": "passed"}, "coverage": {"lines_covered": 1, "lines_total": 4, "branches_covered": 0, "branches_total": 2, "executed_lines": [1], "executed_branches": []}}
    assert regressions(before, before) == ["no line or branch coverage improvement"]
