"""Run the fixture's tests under coverage.py and collect per-test outcomes."""

import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from typing import Any


TIMEOUT_SECONDS = 60
# Only these variables reach the test process, so credentials in the environment are not inherited.
ENV_KEYS = ("SYSTEMROOT", "TEMP", "TMP", "APPDATA", "HOME", "USERPROFILE")


class ReportError(ValueError):
    """Raised when a pytest JUnit or coverage.py JSON report is malformed or inconsistent."""


def measure(workspace: Path, module_name: str) -> dict[str, Any]:
    """Return {'ok', 'error', 'tests', 'coverage'} for the current workspace."""
    try:
        _target_module_path(workspace, module_name)
    except ReportError as error:
        return _failed(str(error))

    with tempfile.TemporaryDirectory() as report_dir:
        junit_path = Path(report_dir) / "junit.xml"
        json_path = Path(report_dir) / "coverage.json"
        # An explicit config and rootdir stop discovery of parent-directory settings.
        config_path = Path(report_dir) / "pytest.ini"
        config_path.write_text("[pytest]\n", encoding="utf-8")
        env = {key: os.environ[key] for key in ENV_KEYS if key in os.environ}
        env.update(
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=str(workspace),
            COVERAGE_FILE=str(Path(report_dir) / ".coverage"),
        )
        command = [
            sys.executable, "-m", "pytest", "tests",
            "-c", str(config_path), "--rootdir", str(workspace), "--noconftest",
            "-p", "pytest_cov.plugin", "-p", "no:cacheprovider",
            f"--cov={module_name}", "--cov-branch", f"--cov-config={config_path}",
            f"--cov-report=json:{json_path}", f"--junitxml={junit_path}", "-q",
        ]
        try:
            result = subprocess.run(
                command, cwd=workspace, env=env, capture_output=True, text=True,
                timeout=TIMEOUT_SECONDS, check=False,
            )
        except subprocess.TimeoutExpired:
            return _failed("pytest timed out")

        if not junit_path.exists() or not json_path.exists():
            output = f"{result.stdout[-800:]}{result.stderr[-800:]}"
            return _failed(f"pytest exit {result.returncode} without reports: {output}")

        try:
            tests, details = parse_junit_report(junit_path.read_bytes())
            coverage = parse_coverage_report(json_path.read_bytes(), workspace, module_name)
        except (OSError, ReportError) as error:
            return _failed(f"invalid measurement report: {error}")

    failed = sorted(name for name, outcome in tests.items() if outcome != "passed")
    ok = result.returncode == 0 and bool(tests) and not failed
    return {
        "ok": ok,
        "error": "" if ok else f"pytest exit {result.returncode}; not passed: {failed} {details}",
        "tests": tests,
        "coverage": coverage,
    }


def _failed(error: str) -> dict[str, Any]:
    return {"ok": False, "error": error, "tests": {}, "coverage": None}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _decode_text(raw: bytes | str, label: str) -> str:
    if isinstance(raw, bytes):
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ReportError(f"{label} is not valid UTF-8: {error}") from error
    if isinstance(raw, str):
        return raw
    raise ReportError(f"{label} must be bytes or str")


def _parse_non_neg_attr(element: ET.Element, attr: str) -> int | None:
    raw = element.get(attr)
    if raw is None:
        return None
    if not raw.isdigit():
        raise ReportError(f"invalid junit testsuite attribute {attr}={raw!r}")
    return int(raw)


def parse_junit_report(raw: bytes | str) -> tuple[dict[str, str], list[str]]:
    """Parse and validate a pytest JUnit XML report; fail closed on malformed or duplicate entries."""
    text = _decode_text(raw, "junit report")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ReportError(f"malformed junit XML: {error}") from error

    if root.tag == "testsuite":
        suites = [root]
    elif root.tag == "testsuites":
        if any(child.tag != "testsuite" for child in root):
            raise ReportError("unexpected element under junit testsuites root")
        suites = list(root)
    else:
        raise ReportError(f"unexpected junit root element: {root.tag!r}")

    tests: dict[str, str] = {}
    details: list[str] = []
    for suite in suites:
        cases = suite.findall("testcase")
        outcome_counts = {"failure": 0, "error": 0, "skipped": 0}
        for case in cases:
            classname = case.get("classname")
            name = case.get("name")
            if not isinstance(classname, str) or not classname.strip():
                raise ReportError("junit testcase missing classname")
            if not isinstance(name, str) or not name.strip():
                raise ReportError("junit testcase missing name")
            test_id = f"{classname}::{name}"
            if test_id in tests:
                raise ReportError(f"duplicate testcase in junit report: {test_id}")

            case_outcomes: list[str] = []
            for child in case:
                if child.tag in outcome_counts:
                    outcome_counts[child.tag] += 1
                    case_outcomes.append(child.tag)
                    details.append(f"{name}: {(child.get('message') or '')[:300]}")

            if "error" in case_outcomes:
                outcome = "error"
            elif "failure" in case_outcomes:
                outcome = "failure"
            elif "skipped" in case_outcomes:
                outcome = "skipped"
            else:
                outcome = "passed"
            tests[test_id] = outcome

        expected_tests = _parse_non_neg_attr(suite, "tests")
        if expected_tests is not None and expected_tests != len(cases):
            raise ReportError(
                f"junit testsuite tests={expected_tests} does not match {len(cases)} testcase(s)"
            )
        for attr, tag in (("failures", "failure"), ("errors", "error"), ("skipped", "skipped")):
            expected = _parse_non_neg_attr(suite, attr)
            if expected is not None and expected != outcome_counts[tag]:
                raise ReportError(
                    f"junit testsuite {attr}={expected} does not match {outcome_counts[tag]} {tag} element(s)"
                )

    return tests, details


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReportError(f"duplicate key in coverage JSON: {key!r}")
        result[key] = value
    return result


def _target_module_path(workspace: Path, module_name: str) -> Path:
    if not isinstance(module_name, str) or not module_name:
        raise ReportError(f"invalid module name: {module_name!r}")
    parts = module_name.split(".")
    if not all(part.isidentifier() for part in parts):
        raise ReportError(f"invalid module name: {module_name!r}")
    return (workspace / Path(*parts).with_suffix(".py")).resolve(strict=False)


def _validate_line_list(value: Any, field: str) -> list[int]:
    if not isinstance(value, list):
        raise ReportError(f"coverage {field} must be a list")
    seen: set[int] = set()
    lines: list[int] = []
    for item in value:
        if not _is_int(item) or item < 1:
            raise ReportError(f"invalid line number in coverage {field}: {item!r}")
        if item in seen:
            raise ReportError(f"duplicate line number in coverage {field}: {item}")
        seen.add(item)
        lines.append(item)
    return lines


def _validate_branch_list(value: Any, field: str) -> list[list[int]]:
    if not isinstance(value, list):
        raise ReportError(f"coverage {field} must be a list")
    seen: set[tuple[int, int]] = set()
    branches: list[list[int]] = []
    for item in value:
        if not isinstance(item, list) or len(item) != 2:
            raise ReportError(f"invalid branch arc in coverage {field}: {item!r}")
        src, dst = item
        if not _is_int(src) or src < 1 or not _is_int(dst) or dst == 0:
            raise ReportError(f"invalid branch arc endpoints in coverage {field}: {item!r}")
        arc = (src, dst)
        if arc in seen:
            raise ReportError(f"duplicate branch arc in coverage {field}: {item!r}")
        seen.add(arc)
        branches.append([src, dst])
    return branches


def _require_non_neg_int(mapping: dict[str, Any], key: str) -> int:
    if key not in mapping:
        raise ReportError(f"coverage summary missing {key!r}")
    value = mapping[key]
    if not _is_int(value) or value < 0:
        raise ReportError(f"coverage summary {key!r} must be a non-negative integer")
    return value


def parse_coverage_report(raw: bytes | str, workspace: Path, module_name: str) -> dict[str, Any]:
    """Parse and validate a coverage.py JSON report for the exact intended target module."""
    expected_path = _target_module_path(workspace, module_name)
    expected_norm = os.path.normcase(str(expected_path))

    text = _decode_text(raw, "coverage report")
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicate_keys)
    except json.JSONDecodeError as error:
        raise ReportError(f"malformed coverage JSON: {error}") from error

    if not isinstance(data, dict):
        raise ReportError("coverage report root must be a JSON object")
    meta = data.get("meta")
    if not isinstance(meta, dict) or meta.get("branch_coverage") is not True:
        raise ReportError("coverage report missing meta.branch_coverage=true")
    files = data.get("files")
    if not isinstance(files, dict):
        raise ReportError("coverage report missing files mapping")

    matches: list[tuple[str, Any]] = []
    for file_key, file_entry in files.items():
        if not isinstance(file_key, str) or not file_key.strip():
            raise ReportError("coverage report contains invalid file key")
        raw_path = Path(file_key)
        if raw_path.is_absolute():
            candidate = raw_path.resolve(strict=False)
        else:
            posix_key = file_key.replace("\\", "/")
            if ".." in PurePosixPath(posix_key).parts:
                continue
            candidate = (workspace / Path(posix_key)).resolve(strict=False)
        if os.path.normcase(str(candidate)) == expected_norm:
            matches.append((file_key, file_entry))

    if not matches:
        raise ReportError("target module missing from coverage report")
    if len(matches) > 1:
        raise ReportError(
            f"ambiguous target module entries in coverage report: {[key for key, _ in matches]}"
        )

    entry = matches[0][1]
    if not isinstance(entry, dict):
        raise ReportError("target module coverage entry must be a JSON object")

    executed_lines = _validate_line_list(entry.get("executed_lines"), "executed_lines")
    missing_lines = _validate_line_list(entry.get("missing_lines"), "missing_lines")
    if set(executed_lines) & set(missing_lines):
        raise ReportError("coverage report has overlapping executed_lines and missing_lines")

    executed_branches = _validate_branch_list(entry.get("executed_branches"), "executed_branches")
    missing_branches = _validate_branch_list(entry.get("missing_branches"), "missing_branches")
    if {tuple(b) for b in executed_branches} & {tuple(b) for b in missing_branches}:
        raise ReportError("coverage report has overlapping executed_branches and missing_branches")

    summary = entry.get("summary")
    if not isinstance(summary, dict):
        raise ReportError("coverage entry missing summary object")
    lines_covered = _require_non_neg_int(summary, "covered_lines")
    lines_total = _require_non_neg_int(summary, "num_statements")
    branches_covered = _require_non_neg_int(summary, "covered_branches")
    branches_total = _require_non_neg_int(summary, "num_branches")

    if lines_covered != len(executed_lines):
        raise ReportError(
            f"coverage summary covered_lines={lines_covered} does not match {len(executed_lines)} executed_lines"
        )
    if lines_total != len(executed_lines) + len(missing_lines):
        raise ReportError(
            f"coverage summary num_statements={lines_total} does not match "
            f"{len(executed_lines) + len(missing_lines)} executed+missing lines"
        )
    if "missing_lines" in summary:
        summary_missing_lines = _require_non_neg_int(summary, "missing_lines")
        if summary_missing_lines != len(missing_lines):
            raise ReportError(
                f"coverage summary missing_lines={summary_missing_lines} does not match {len(missing_lines)} missing_lines"
            )
    if branches_covered != len(executed_branches):
        raise ReportError(
            f"coverage summary covered_branches={branches_covered} does not match {len(executed_branches)} executed_branches"
        )
    if branches_total != len(executed_branches) + len(missing_branches):
        raise ReportError(
            f"coverage summary num_branches={branches_total} does not match "
            f"{len(executed_branches) + len(missing_branches)} executed+missing branches"
        )
    if "missing_branches" in summary:
        summary_missing_branches = _require_non_neg_int(summary, "missing_branches")
        if summary_missing_branches != len(missing_branches):
            raise ReportError(
                f"coverage summary missing_branches={summary_missing_branches} does not match {len(missing_branches)} missing_branches"
            )

    return {
        "lines_covered": lines_covered,
        "lines_total": lines_total,
        "branches_covered": branches_covered,
        "branches_total": branches_total,
        "executed_lines": executed_lines,
        "executed_branches": executed_branches,
        "missing_lines": missing_lines,
        "missing_branches": missing_branches,
    }


def regressions(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """Reasons the candidate run is not acceptable relative to the baseline."""
    if not after["ok"]:
        return [after["error"]]
    problems = [
        f"baseline test no longer passes: {name}"
        for name in sorted(before["tests"])
        if after["tests"].get(name) != "passed"
    ]
    old, new = before["coverage"], after["coverage"]
    lost_lines = set(old["executed_lines"]) - set(new["executed_lines"])
    lost_branches = {tuple(b) for b in old["executed_branches"]} - {
        tuple(b) for b in new["executed_branches"]
    }
    if lost_lines:
        problems.append(f"lines no longer covered: {sorted(lost_lines)}")
    if lost_branches:
        problems.append(f"branches no longer covered: {sorted(lost_branches)}")
    if (
        new["lines_covered"] <= old["lines_covered"]
        and new["branches_covered"] <= old["branches_covered"]
    ):
        problems.append("no line or branch coverage improvement")
    return problems
