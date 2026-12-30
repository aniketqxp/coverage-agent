"""Compare the fixed proposal with the unchanged project tests, offline."""

import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from graph.measure import ENV_KEYS, regressions
from graph.validation import validate
from transfer.experiment import MAX_BYTES, ROOT, SOURCE, parse_cases, prepare, render

PROJECT = ROOT.parent
ORIGINAL_TESTS = ["tests/test_cases.py", "tests/test_workflow.py"]


def measure_suite(directory: Path, candidate: Path | None = None) -> dict:
    tag = "candidate" if candidate else "baseline"
    report = directory / f"{tag}.json"
    junit = directory / f"{tag}.xml"
    config = directory / "pytest.ini"
    config.write_text("[pytest]\n", encoding="utf-8")
    env = {key: os.environ[key] for key in ENV_KEYS if key in os.environ}
    env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=str(PROJECT), COVERAGE_FILE=str(directory / f"{tag}.coverage"))
    command = [sys.executable, "-m", "pytest", *ORIGINAL_TESTS]
    if candidate:
        command.append(str(candidate))
    command += ["-c", str(config), "--rootdir", str(PROJECT), "--noconftest",
                "-p", "pytest_cov.plugin", "-p", "no:cacheprovider", "--cov=graph.measure",
                "--cov-branch", f"--cov-config={config}", f"--cov-report=json:{report}",
                f"--junitxml={junit}", "-q"]
    result = subprocess.run(command, cwd=PROJECT, env=env, capture_output=True,
                            text=True, timeout=180, check=False)
    if not report.is_file() or not junit.is_file():
        raise RuntimeError(f"pytest exited {result.returncode} without reports")
    tests = {}
    for case in ET.parse(junit).getroot().iter("testcase"):
        outcome = next((child.tag for child in case if child.tag in {"failure", "error", "skipped"}), "passed")
        tests[f"{case.get('classname')}::{case.get('name')}"] = outcome
    files = json.loads(report.read_text(encoding="utf-8"))["files"]
    entry = next(value for name, value in files.items() if name.replace("\\", "/") == "graph/measure.py")
    summary = entry["summary"]
    coverage = {"lines_covered": summary["covered_lines"], "lines_total": summary["num_statements"],
                "branches_covered": summary["covered_branches"], "branches_total": summary["num_branches"],
                "executed_lines": entry["executed_lines"], "executed_branches": entry["executed_branches"]}
    ok = result.returncode == 0 and bool(tests) and all(v == "passed" for v in tests.values())
    return {"ok": ok, "error": "" if ok else f"pytest exited {result.returncode} or tests did not pass",
            "tests": tests, "coverage": coverage}


def main():
    with (ROOT / "positive.json").open("rb") as stream:
        doc = parse_cases(stream.read(MAX_BYTES + 1))
    proposal = render(doc)
    with tempfile.TemporaryDirectory(prefix="coverage-transfer-suite-") as tmp:
        directory = Path(tmp)
        fixture = directory / "fixture"
        prepare(fixture)
        validate(proposal, fixture, "measure", SOURCE.read_text(encoding="utf-8"))
        candidate = directory / "test_generated_transfer.py"
        candidate.write_text(proposal.content.replace("from measure import regressions", "from graph.measure import regressions", 1), encoding="utf-8")
        baseline = measure_suite(directory)
        if not baseline["ok"]:
            raise RuntimeError("baseline suite failed")
        after = measure_suite(directory, candidate)
        failures = regressions(baseline, after)
        output = {"baseline_tests": len(baseline["tests"]), "candidate_tests": len(after["tests"]),
                  "baseline_coverage": {k: v for k, v in baseline["coverage"].items() if not k.startswith("executed_")},
                  "candidate_coverage": {k: v for k, v in after["coverage"].items() if not k.startswith("executed_")},
                  "retained_baseline_tests": all(after["tests"].get(name) == "passed" for name in baseline["tests"]),
                  "accepted": not failures, "failures": failures}
        print(json.dumps(output, indent=2))
        return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
