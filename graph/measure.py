"""Run the fixture's tests under coverage.py and collect per-test outcomes."""

import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


TIMEOUT_SECONDS = 60
# Only these variables reach the test process, so credentials in the environment are not inherited.
ENV_KEYS = ("SYSTEMROOT", "TEMP", "TMP", "APPDATA", "HOME", "USERPROFILE")


def measure(workspace: Path, module_name: str) -> dict[str, Any]:
    """Return {'ok', 'error', 'tests', 'coverage'} for the current workspace."""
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

        tests: dict[str, str] = {}
        details: list[str] = []
        for case in ET.parse(junit_path).getroot().iter("testcase"):
            outcome = "passed"
            for child in case:
                if child.tag in {"failure", "error", "skipped"}:
                    outcome = child.tag
                    details.append(f"{case.get('name')}: {(child.get('message') or '')[:300]}")
            tests[f"{case.get('classname')}::{case.get('name')}"] = outcome

        files = json.loads(json_path.read_text(encoding="utf-8"))["files"]
        entry = next((v for k, v in files.items() if Path(k).name == f"{module_name}.py"), None)
        if entry is None:
            return _failed("target module missing from coverage report")

    summary = entry["summary"]
    failed = sorted(name for name, outcome in tests.items() if outcome != "passed")
    ok = result.returncode == 0 and bool(tests) and not failed
    return {
        "ok": ok,
        "error": "" if ok else f"pytest exit {result.returncode}; not passed: {failed} {details}",
        "tests": tests,
        "coverage": {
            "lines_covered": summary["covered_lines"],
            "lines_total": summary["num_statements"],
            "branches_covered": summary["covered_branches"],
            "branches_total": summary["num_branches"],
            "executed_lines": entry["executed_lines"],
            "executed_branches": entry["executed_branches"],
            "missing_lines": entry["missing_lines"],
            "missing_branches": entry["missing_branches"],
        },
    }


def _failed(error: str) -> dict[str, Any]:
    return {"ok": False, "error": error, "tests": {}, "coverage": None}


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
