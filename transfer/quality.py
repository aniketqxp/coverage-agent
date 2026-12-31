"""Offline, fixed behavioral mutation replay for the transfer experiment."""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from graph.measure import ENV_KEYS, TIMEOUT_SECONDS
from graph.validation import validate
from transfer.experiment import ROOT, SOURCE, parse_cases, prepare, render, run

POSITIVE_SHA256 = "edb82f4d32b1ceb029276fd31908d0e422a90ec254d7f304ad2e71966013e575"
MUTANTS = {
    "ignore_candidate_failure": (
        'if not after["ok"]:', 'if False and not after["ok"]:'),
    "ignore_baseline_test_regression": (
        'if after["tests"].get(name) != "passed"',
        'if False and after["tests"].get(name) != "passed"'),
    "reverse_lost_lines": (
        'set(old["executed_lines"]) - set(new["executed_lines"])',
        'set(new["executed_lines"]) - set(old["executed_lines"])'),
    "reverse_lost_branches": (
        '{tuple(b) for b in old["executed_branches"]} - {\n        tuple(b) for b in new["executed_branches"]\n    }',
        '{tuple(b) for b in new["executed_branches"]} - {\n        tuple(b) for b in old["executed_branches"]\n    }'),
    "require_both_gains": (
        'and new["branches_covered"] <= old["branches_covered"]',
        'or new["branches_covered"] <= old["branches_covered"]'),
}


def mutate(source, name):
    if name == "original":
        return source
    old, new = MUTANTS[name]
    if source.count(old) != 1:
        raise RuntimeError(f"mutation anchor changed: {name}")
    return source.replace(old, new, 1)


def classify(returncode, report, expected_names):
    """A detection needs an assertion failure, complete collection, and no errors."""
    if report is None:
        return {"status": "invalid", "tests": {}}
    try:
        root = ET.fromstring(report)
    except ET.ParseError:
        return {"status": "invalid", "tests": {}}
    cases = list(root.iter("testcase"))
    results = {}
    valid = len(cases) == len(expected_names)
    for case in cases:
        name = case.get("name")
        if name not in expected_names or name in results:
            valid = False
        outcomes = list(case)
        if not outcomes:
            results[name] = "passed"
        elif (len(outcomes) == 1 and outcomes[0].tag == "failure"
              and "AssertionError" in (outcomes[0].text or "")):
            results[name] = "assertion_failure"
        else:
            results[name] = "error"
            valid = False
    if set(results) != set(expected_names):
        valid = False
    failures = any(v == "assertion_failure" for v in results.values())
    if (failures and returncode != 1) or (not failures and returncode != 0):
        valid = False
    return {"status": ("detected" if failures else "survived") if valid else "invalid",
            "tests": results}


def _execute(workspace, test_file, expected_names):
    with tempfile.TemporaryDirectory(prefix="quality-report-") as temp:
        report = Path(temp) / "junit.xml"
        config = Path(temp) / "pytest.ini"
        config.write_text("[pytest]\n", encoding="utf-8")
        env = {key: os.environ[key] for key in ENV_KEYS if key in os.environ}
        env.update(PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONDONTWRITEBYTECODE="1",
                   PYTHONPATH=str(workspace))
        command = [sys.executable, "-m", "pytest", test_file, "-c", str(config),
                   "--rootdir", str(workspace), "--noconftest", "-p", "no:cacheprovider",
                   f"--junitxml={report}", "-q"]
        try:
            result = subprocess.run(command, cwd=workspace, env=env, capture_output=True,
                                    text=True, timeout=TIMEOUT_SECONDS, check=False)
        except subprocess.TimeoutExpired:
            return {"status": "invalid", "tests": {}}
        data = report.read_bytes() if report.exists() else None
        return classify(result.returncode, data, expected_names)


def replay_one(name, doc):
    """Run baseline and proposal in their own disposable copies."""
    results = {}
    for group in ("baseline", "proposal"):
        with tempfile.TemporaryDirectory(prefix="coverage-quality-") as temp:
            workspace = Path(temp) / "fixture"
            prepare(workspace)
            source = (workspace / "measure.py").read_text(encoding="utf-8")
            (workspace / "measure.py").write_text(mutate(source, name), encoding="utf-8")
            if group == "baseline":
                file = "tests/test_existing.py"
                names = {"test_identical_measurements_have_no_improvement"}
            else:
                proposal = render(doc)
                destination = validate(proposal, workspace, "measure", SOURCE.read_text(encoding="utf-8"))
                destination.write_text(proposal.content, encoding="utf-8")
                file = proposal.path
                names = {f"test_{case['name']}" for case in doc["cases"]}
            results[group] = _execute(workspace, file, names)
    return results


def experiment():
    raw = (ROOT / "positive.json").read_bytes()
    digest = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    if digest != POSITIVE_SHA256:
        raise RuntimeError("recorded positive proposal changed")
    positive = parse_cases(raw)
    weak = copy.deepcopy(positive)
    weak["cases"] = [case for case in weak["cases"] if case["name"] == "line_gain"]
    if len(weak["cases"]) != 1:
        raise RuntimeError("recorded line_gain case missing or duplicated")
    weak_raw = json.dumps(weak).encode("utf-8")
    groups = {"positive": (positive, raw), "weak": (weak, weak_raw)}
    output = {"positive_lf_sha256": digest, "proposals": {}}
    for group, (doc, encoded) in groups.items():
        acceptance = run(encoded)
        if not acceptance.get("accepted"):
            raise RuntimeError(f"{group} proposal was not accepted: {acceptance.get('failures')}")
        results = {name: replay_one(name, doc) for name in ("original", *MUTANTS)}
        if any(result["status"] != "survived" for result in results["original"].values()):
            raise RuntimeError(f"{group} did not pass on original")
        if any(result["status"] == "invalid" for row in results.values() for result in row.values()):
            raise RuntimeError(f"{group} replay encountered an invalid run")
        output["proposals"][group] = {"acceptance": acceptance, "replay": results}
    return output


def main():
    print(json.dumps(experiment(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
