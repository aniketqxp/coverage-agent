"""Offline report-parsing and fail-closed contract tests for graph.measure."""

import json
import subprocess
from pathlib import Path

import pytest

from graph.graph import FIXTURE
from graph.measure import (
    ReportError,
    measure,
    parse_coverage_report,
    parse_junit_report,
)


def _valid_junit(body: str = '<testcase classname="tests.test_existing" name="test_a" />', **attrs: str) -> str:
    defaults = {"name": "pytest", "tests": "1", "failures": "0", "errors": "0", "skipped": "0"}
    defaults.update(attrs)
    attr_text = " ".join(f'{k}="{v}"' for k, v in defaults.items())
    return f'<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite {attr_text}>{body}</testsuite></testsuites>'


def _valid_entry(
    executed_lines=None,
    missing_lines=None,
    executed_branches=None,
    missing_branches=None,
    summary_overrides=None,
) -> dict:
    executed_lines = [4, 5] if executed_lines is None else executed_lines
    missing_lines = [6] if missing_lines is None else missing_lines
    executed_branches = [[5, -4]] if executed_branches is None else executed_branches
    missing_branches = [[5, 6]] if missing_branches is None else missing_branches
    summary = {
        "covered_lines": len(executed_lines),
        "num_statements": len(executed_lines) + len(missing_lines),
        "missing_lines": len(missing_lines),
        "covered_branches": len(executed_branches),
        "num_branches": len(executed_branches) + len(missing_branches),
        "missing_branches": len(missing_branches),
    }
    if summary_overrides:
        summary.update(summary_overrides)
    return {
        "executed_lines": executed_lines,
        "missing_lines": missing_lines,
        "executed_branches": executed_branches,
        "missing_branches": missing_branches,
        "summary": summary,
    }


def _valid_coverage_json(files: dict | None = None, *, branch_coverage: bool = True) -> str:
    if files is None:
        files = {"toy_pricing.py": _valid_entry()}
    return json.dumps({"meta": {"format": 3, "branch_coverage": branch_coverage}, "files": files})


def _stub_pytest_reports(monkeypatch, junit_payload: bytes, cov_payload: bytes, returncode: int = 0):
    """Replace subprocess.run inside graph.measure to write invented report files without running tests."""
    def fake_run(command, cwd, env, capture_output, text, timeout, check):
        for arg in command:
            if arg.startswith("--junitxml="):
                Path(arg.split("=", 1)[1]).write_bytes(junit_payload)
            elif arg.startswith("--cov-report=json:"):
                Path(arg.split(":", 1)[1]).write_bytes(cov_payload)
        return subprocess.CompletedProcess(command, returncode, stdout="", stderr="")

    monkeypatch.setattr("graph.measure.subprocess.run", fake_run)


# --- JUnit XML parsing and fail-closed checks ---

@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"<testsuites><testsuite><testcase",
        b"\xff\xfe<testsuite/>",
        b"<other><testcase classname='a' name='b'/></other>",
        b"<testsuites><testcase classname='a' name='b'/></testsuites>",
        _valid_junit('<testcase name="test_a" />').encode(),
        _valid_junit('<testcase classname="tests.test_a" />').encode(),
        _valid_junit('<testcase classname="   " name="test_a" />').encode(),
        _valid_junit(tests="2").encode(),
        _valid_junit(failures="1").encode(),
        _valid_junit(errors="1").encode(),
        _valid_junit(skipped="1").encode(),
        _valid_junit(tests="-1").encode(),
    ],
)
def test_parse_junit_rejects_malformed_or_contradictory_xml(payload):
    with pytest.raises(ReportError):
        parse_junit_report(payload)


def test_parse_junit_rejects_duplicate_classname_and_name():
    dup_xml = _valid_junit(
        '<testcase classname="tests.test_a" name="test_x"><failure message="boom"/></testcase>'
        '<testcase classname="tests.test_a" name="test_x" />',
        tests="2",
        failures="1",
    )
    with pytest.raises(ReportError, match="duplicate testcase"):
        parse_junit_report(dup_xml)


def test_parse_junit_preserves_failure_severity_when_multiple_outcome_tags():
    xml = _valid_junit(
        '<testcase classname="tests.test_a" name="test_x">'
        '<failure message="bad assert" />'
        '<skipped message="later skip" />'
        "</testcase>",
        tests="1",
        failures="1",
        skipped="1",
    )
    tests, details = parse_junit_report(xml)
    assert tests == {"tests.test_a::test_x": "failure"}
    assert len(details) == 2


# --- Coverage JSON target resolution, schema, branches, and consistency ---

def test_parse_coverage_selects_exact_target_over_earlier_nested_basename(tmp_path):
    nested_entry = _valid_entry(executed_lines=[1], missing_lines=[], executed_branches=[], missing_branches=[])
    target_entry = _valid_entry(
        executed_lines=[4, 5],
        missing_lines=[6],
        executed_branches=[[5, -4]],
        missing_branches=[[5, 6]],
    )
    raw = _valid_coverage_json({"nested/toy_pricing.py": nested_entry, "toy_pricing.py": target_entry})
    cov = parse_coverage_report(raw, tmp_path, "toy_pricing")
    assert cov["lines_covered"] == 2
    assert cov["lines_total"] == 3
    assert cov["executed_branches"] == [[5, -4]]
    assert cov["missing_branches"] == [[5, 6]]


def test_parse_coverage_accepts_exact_absolute_target_and_negative_exit_arcs(tmp_path):
    target_abs = str((tmp_path / "toy_pricing.py").resolve())
    raw = _valid_coverage_json(
        {
            target_abs: _valid_entry(
                executed_lines=[1, 2],
                missing_lines=[],
                executed_branches=[[2, -1]],
                missing_branches=[],
            )
        }
    )
    cov = parse_coverage_report(raw, tmp_path, "toy_pricing")
    assert cov["executed_branches"] == [[2, -1]]
    assert cov["branches_covered"] == 1
    assert cov["branches_total"] == 1


def test_parse_coverage_rejects_nested_only_or_traversal_or_ambiguous_target(tmp_path):
    nested_only = _valid_coverage_json({"nested/toy_pricing.py": _valid_entry()})
    with pytest.raises(ReportError, match="missing"):
        parse_coverage_report(nested_only, tmp_path, "toy_pricing")

    traversal_only = _valid_coverage_json({"sub/../toy_pricing.py": _valid_entry()})
    with pytest.raises(ReportError, match="missing"):
        parse_coverage_report(traversal_only, tmp_path, "toy_pricing")

    ambiguous = _valid_coverage_json(
        {"toy_pricing.py": _valid_entry(), "./toy_pricing.py": _valid_entry()}
    )
    with pytest.raises(ReportError, match="ambiguous"):
        parse_coverage_report(ambiguous, tmp_path, "toy_pricing")


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b'{"meta": {"branch_coverage": true}, "files":',
        b"\xff\xfe{}",
        b"[]",
        b'{"meta": {"branch_coverage": false}, "files": {"toy_pricing.py": {}}}',
        b'{"files": {"toy_pricing.py": {}}}',
        b'{"meta": {"branch_coverage": true}, "files": {"toy_pricing.py": {}, "toy_pricing.py": {}}}',
    ],
)
def test_parse_coverage_rejects_malformed_or_invalid_envelope(raw, tmp_path):
    with pytest.raises(ReportError):
        parse_coverage_report(raw, tmp_path, "toy_pricing")


@pytest.mark.parametrize(
    "entry",
    [
        # Summary count mismatches
        _valid_entry(summary_overrides={"covered_lines": 99}),
        _valid_entry(summary_overrides={"num_statements": 99}),
        _valid_entry(summary_overrides={"missing_lines": 99}),
        _valid_entry(summary_overrides={"covered_branches": 99}),
        _valid_entry(summary_overrides={"num_branches": 99}),
        _valid_entry(summary_overrides={"missing_branches": 99}),
        # Overlapping / duplicate / invalid types
        _valid_entry(executed_lines=[4, 5], missing_lines=[5]),
        _valid_entry(executed_lines=[4, 4], missing_lines=[6]),
        _valid_entry(executed_lines=[True, 5], missing_lines=[6]),
        _valid_entry(executed_lines=[0, 5], missing_lines=[6]),
        _valid_entry(executed_branches=[[5, 6]], missing_branches=[[5, 6]]),
        _valid_entry(executed_branches=[[5, 0]], missing_branches=[[5, 6]]),
        _valid_entry(executed_branches=[[0, 6]], missing_branches=[[5, 6]]),
        _valid_entry(executed_branches=[[-5, 6]], missing_branches=[[5, 6]]),
        _valid_entry(executed_branches=[[5, 6, 7]], missing_branches=[[5, 6]]),
        _valid_entry(summary_overrides={"covered_lines": True}),
    ],
)
def test_parse_coverage_rejects_inconsistent_counts_and_invalid_entries(entry, tmp_path):
    raw = _valid_coverage_json({"toy_pricing.py": entry})
    with pytest.raises(ReportError):
        parse_coverage_report(raw, tmp_path, "toy_pricing")


# --- measure() fail-closed integration with invented reports ---

@pytest.mark.parametrize(
    "junit_bytes, cov_bytes",
    [
        (b"<truncated", _valid_coverage_json().encode()),
        (_valid_junit().encode(), b'{"truncated":'),
        (
            _valid_junit(
                '<testcase classname="tests.test_a" name="test_x"><failure message="x"/></testcase>'
                '<testcase classname="tests.test_a" name="test_x"/>',
                tests="2",
                failures="1",
            ).encode(),
            _valid_coverage_json().encode(),
        ),
        (
            _valid_junit().encode(),
            _valid_coverage_json({"sub/toy_pricing.py": _valid_entry()}).encode(),
        ),
        (
            _valid_junit().encode(),
            _valid_coverage_json({"toy_pricing.py": _valid_entry(summary_overrides={"covered_lines": 5})}).encode(),
        ),
    ],
)
def test_measure_fails_closed_on_invalid_reports(monkeypatch, tmp_path, junit_bytes, cov_bytes):
    _stub_pytest_reports(monkeypatch, junit_bytes, cov_bytes, returncode=0)
    result = measure(tmp_path, "toy_pricing")
    assert result["ok"] is False
    assert result["tests"] == {}
    assert result["coverage"] is None
    assert "invalid measurement report" in result["error"]


def test_measure_rejects_invalid_module_name(tmp_path):
    result = measure(tmp_path, "../toy_pricing")
    assert result["ok"] is False
    assert result["coverage"] is None
    assert "invalid module name" in result["error"]


def test_measure_preserves_real_toy_fixture_baseline():
    result = measure(FIXTURE, "toy_pricing")
    assert result["ok"] is True
    assert result["tests"] == {"tests.test_existing::test_light_parcel": "passed"}
    cov = result["coverage"]
    assert (cov["lines_covered"], cov["lines_total"]) == (7, 17)
    assert (cov["branches_covered"], cov["branches_total"]) == (3, 12)
