"""Checks for the fixed data-only transfer adapter and verification boundary."""
import json

import pytest

from transfer.experiment import CaseError, parse_cases, render, run


def record():
    return {"ok": True, "error": "", "tests": {"existing": "passed"}, "coverage": {
        "lines_covered": 1, "lines_total": 4, "branches_covered": 0, "branches_total": 2,
        "executed_lines": [1], "executed_branches": [],
    }}


def document():
    before, after = record(), record()
    after["ok"] = False
    after["error"] = "pytest failed"
    return {"schema_version": 1, "source": "agent-authored", "cases": [
        {"name": "failed_run", "before": before, "after": after, "expect": []}
    ]}


def encoded(value):
    return json.dumps(value).encode()


def test_wrong_expected_value_is_rejected_and_baseline_retained():
    result = run(encoded(document()))
    assert result["baseline"]["ok"]
    assert not result["accepted"]
    assert result["candidate"]["tests"]["tests.test_existing::test_identical_measurements_have_no_improvement"] == "passed"
    assert result["candidate"]["tests"]["tests.test_generated_transfer::test_failed_run"] == "failure"
    assert result["failures"]


def test_data_is_quoted_as_literal():
    doc = document()
    doc["cases"][0]["after"]["error"] = "x'); __import__('os').system('bad'); #"
    proposal = render(parse_cases(encoded(doc)))
    assert "__import__" in proposal.content
    # Literal data can contain text resembling code, but cannot introduce statements.
    import ast
    tree = ast.parse(proposal.content)
    assert len(tree.body) == 2
    assert len(tree.body[1].body) == 1


@pytest.mark.parametrize("mutation", [
    lambda d: d.update(path="tests/conftest.py"),
    lambda d: d["cases"][0].update(name="x(): pass"),
    lambda d: d["cases"][0].update(expect={"exec": "bad"}),
    lambda d: d["cases"][0]["after"]["coverage"].update(executed_lines=[True]),
    lambda d: d["cases"].extend(d["cases"] * 10),
])
def test_rejects_out_of_schema_data(mutation):
    doc = document()
    mutation(doc)
    with pytest.raises(CaseError):
        parse_cases(encoded(doc))


def test_rejects_duplicate_keys_and_oversized_input():
    with pytest.raises(CaseError):
        parse_cases(b'{"schema_version": 1, "schema_version": 1}')
    with pytest.raises(CaseError):
        parse_cases(b" " * 12001)


def test_recorded_cases_improve_coverage():
    from pathlib import Path
    cases = Path(__file__).resolve().parents[1] / "transfer" / "positive.json"
    result = run(cases.read_bytes())
    assert result["accepted"]
    assert all(outcome == "passed" for outcome in result["candidate"]["tests"].values())
    old, new = result["baseline"]["coverage"], result["candidate"]["coverage"]
    assert new["lines_covered"] > old["lines_covered"]
    assert new["branches_covered"] > old["branches_covered"]
