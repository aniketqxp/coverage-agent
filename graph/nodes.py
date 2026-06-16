import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from graph.state import CoverageState


MIN_MODULE_COVERAGE = 85.0


def auditor(state: CoverageState) -> CoverageState:
    repo_path = Path(state["repo_path"])
    coverage_path = repo_path / "coverage.xml"
    command = [
        sys.executable,
        "-m",
        "pytest",
        "--cov",
        "--cov-report=xml",
        "--cov-report=term-missing",
        "-q",
    ]

    print(f"Auditor: running coverage in {repo_path}")
    result = subprocess.run(
        command,
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        print(result.stderr)
        result.check_returncode()

    coverage_tree = ET.parse(coverage_path)
    coverage_root = coverage_tree.getroot()
    coverage_before = float(coverage_root.attrib["line-rate"]) * 100

    target_modules: list[str] = []
    for class_node in coverage_root.findall(".//class"):
        filename = class_node.attrib.get("filename")
        line_rate = class_node.attrib.get("line-rate")
        if filename is None or line_rate is None:
            continue

        module_coverage = float(line_rate) * 100
        if module_coverage < MIN_MODULE_COVERAGE:
            target_modules.append(filename)

    updated_state: CoverageState = {
        **state,
        "coverage_before": coverage_before,
        "target_modules": target_modules,
    }
    return updated_state


def writer(state: CoverageState) -> CoverageState:
    print(f"Writer: would call Claude Agent SDK for module {state['current_module']}")
    return state


def verifier(state: CoverageState) -> CoverageState:
    print("Verifier: would re-run pytest --cov and check coverage delta")
    return state
