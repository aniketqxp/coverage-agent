import os
import re
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from graph.state import CoverageState


MIN_MODULE_COVERAGE = 85.0


def _pytest_targets() -> list[str]:
    raw_targets = os.environ.get("COVERAGE_AGENT_PYTEST_ARGS", "")
    return shlex.split(raw_targets, posix=False)


def _coverage_command(include_term_missing: bool) -> list[str]:
    command = [
        sys.executable,
        "-m",
        "pytest",
        *_pytest_targets(),
        "--cov",
        "--cov-report=xml",
        "-q",
    ]
    if include_term_missing:
        command.insert(-1, "--cov-report=term-missing")
    return command


def _run_pytest_coverage(repo_path: Path, include_term_missing: bool) -> subprocess.CompletedProcess[str]:
    command = _coverage_command(include_term_missing)
    coverage_path = repo_path / "coverage.xml"
    if coverage_path.exists():
        coverage_path.unlink()

    return subprocess.run(
        command,
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=False,
    )


def _parse_coverage(coverage_path: Path) -> tuple[float, list[str]]:
    coverage_tree = ET.parse(coverage_path)
    coverage_root = coverage_tree.getroot()
    overall_coverage = float(coverage_root.attrib["line-rate"]) * 100

    target_modules: list[str] = []
    for class_node in coverage_root.findall(".//class"):
        filename = class_node.attrib.get("filename")
        line_rate = class_node.attrib.get("line-rate")
        if filename is None or line_rate is None:
            continue

        module_coverage = float(line_rate) * 100
        if module_coverage < MIN_MODULE_COVERAGE:
            target_modules.append(filename)

    return overall_coverage, target_modules


def _failed_test_names(output: str) -> list[str]:
    failed_names = re.findall(r"FAILED ([^\s]+)", output)
    error_names = re.findall(r"ERROR ([^\s]+)", output)
    return failed_names + error_names


def auditor(state: CoverageState) -> CoverageState:
    repo_path = Path(state["repo_path"])
    coverage_path = repo_path / "coverage.xml"

    print(f"Auditor: running coverage in {repo_path}")
    result = _run_pytest_coverage(repo_path, include_term_missing=True)

    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        result.check_returncode()

    coverage_before, target_modules = _parse_coverage(coverage_path)
    current_module = target_modules[0] if target_modules else ""
    print(f"Auditor: coverage_before={coverage_before:.2f}")
    print(f"Auditor: target_modules={target_modules}")

    updated_state: CoverageState = {
        **state,
        "coverage_before": coverage_before,
        "target_modules": target_modules,
        "current_module": current_module,
    }
    return updated_state


def writer(state: CoverageState) -> CoverageState:
    prompt = f"""You are improving pytest coverage for taigaio/taiga-back.

Target module: {state['current_module']}

Rules:
- Add tests only; do not modify existing tests.
- Keep the change scoped to this single module.
- Use pytest style consistent with the Taiga test suite.
- Exercise uncovered branches and edge cases shown by coverage.py.
- Keep max_budget_usd=0.50 when this prompt is sent through claude_agent_sdk.query().

Return only the test changes needed for this module."""
    print(f"Writer: target_module={state['current_module']}")
    print("Writer: prompt:")
    print(prompt)
    return {
        **state,
        "retry_count": state["retry_count"] + 1,
    }


def verifier(state: CoverageState) -> CoverageState:
    repo_path = Path(state["repo_path"])
    coverage_path = repo_path / "coverage.xml"

    print("Verifier: running coverage comparison")
    result = _run_pytest_coverage(repo_path, include_term_missing=False)
    combined_output = f"{result.stdout}\n{result.stderr}"

    failed_tests = _failed_test_names(combined_output)
    if result.returncode != 0 and not failed_tests:
        failed_tests = [f"pytest exited with status {result.returncode}"]

    coverage_after, _ = _parse_coverage(coverage_path)
    coverage_delta = coverage_after - state["coverage_before"]

    if coverage_after > state["coverage_before"] and not failed_tests:
        failures: list[str] = []
    else:
        failures = failed_tests or ["coverage did not increase"]

    print(f"Verifier: coverage_before={state['coverage_before']:.2f}")
    print(f"Verifier: coverage_after={coverage_after:.2f}")
    print(f"Verifier: coverage_delta={coverage_delta:.2f}")
    print(f"Verifier: failures={failures}")

    return {
        **state,
        "coverage_after": coverage_after,
        "failures": failures,
    }
