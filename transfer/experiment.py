"""Fixed offline transfer experiment for graph.measure.regressions."""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from graph.measure import measure, regressions
from graph.nodes import snapshot
from graph.validation import validate
from graph.writers import Proposal

ROOT = Path(__file__).resolve().parent
# Archived frozen snapshot of graph/measure.py at commit e04481f (pre-sorted-test-name fix),
# preserved so the historical 0/5, 2/5, 4/5 experiment hashes remain reproducible.
SOURCE = ROOT / "frozen" / "measure.py"
MAX_BYTES = 12000
MAX_CASES = 10
NAME = re.compile(r"[a-z0-9_]{1,40}\Z")
FROZEN = {
    SOURCE: "b2d659f97e64700022a536ccf3b46090e8900b0a111bf3f61d68f6db5673f6e1",
    ROOT / "CONTRACT.md": "8e618e9d8730031fa08aa55c7240b25152755c69ac174a42355a3634fe017d72",
    ROOT / "baseline" / "tests" / "test_existing.py": "9a11f80ac87245f85ead203f5fff9e2a79f8c82c86386ee0a95b40402faf7b0c",
}


class CaseError(ValueError):
    pass


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CaseError("duplicate key")
        result[key] = value
    return result


def _record(value):
    if not isinstance(value, dict) or set(value) != {"ok", "error", "tests", "coverage"}:
        raise CaseError("invalid record")
    if type(value["ok"]) is not bool or not isinstance(value["error"], str) or len(value["error"]) > 200:
        raise CaseError("invalid status")
    tests = value["tests"]
    if not isinstance(tests, dict) or len(tests) > 10 or any(
        not isinstance(k, str) or not NAME.fullmatch(k) or v not in ("passed", "failure", "skipped")
        for k, v in tests.items()
    ):
        raise CaseError("invalid tests")
    cov = value["coverage"]
    counts = {"lines_covered", "lines_total", "branches_covered", "branches_total"}
    if not isinstance(cov, dict) or set(cov) != counts | {"executed_lines", "executed_branches"}:
        raise CaseError("invalid coverage")
    if any(type(cov[k]) is not int or not 0 <= cov[k] <= 100 for k in counts):
        raise CaseError("invalid counts")
    def line(n):
        return type(n) is int and 0 <= n <= 100
    lines, branches = cov["executed_lines"], cov["executed_branches"]
    if not isinstance(lines, list) or len(lines) > 20 or not all(line(n) for n in lines):
        raise CaseError("invalid lines")
    if not isinstance(branches, list) or len(branches) > 20 or any(
        not isinstance(b, list) or len(b) != 2 or not all(line(n) for n in b) for b in branches
    ):
        raise CaseError("invalid branches")


def parse_cases(raw):
    if len(raw) > MAX_BYTES:
        raise CaseError("document too large")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError) as error:
        raise CaseError("invalid JSON") from error
    if not isinstance(doc, dict) or set(doc) != {"schema_version", "source", "cases"}:
        raise CaseError("invalid document keys")
    if type(doc["schema_version"]) is not int or doc["schema_version"] != 1:
        raise CaseError("invalid version")
    if doc["source"] != "agent-authored":
        raise CaseError("invalid source")
    cases = doc["cases"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= MAX_CASES:
        raise CaseError("invalid cases count")
    names = set()
    for case in cases:
        if not isinstance(case, dict) or set(case) != {"name", "before", "after", "expect"}:
            raise CaseError("invalid case keys")
        name = case["name"]
        if not isinstance(name, str) or not NAME.fullmatch(name) or name in names:
            raise CaseError("invalid or duplicate case name")
        names.add(name)
        _record(case["before"])
        _record(case["after"])
        expected = case["expect"]
        if not isinstance(expected, list) or len(expected) > 20 or any(
            not isinstance(v, str) or len(v) > 200 for v in expected
        ):
            raise CaseError("invalid expectation")
    return doc


def render(doc):
    lines = ["from measure import regressions"]
    for case in doc["cases"]:
        lines.extend(["", "", f"def test_{case['name']}():",
                      f"    assert regressions({case['before']!r}, {case['after']!r}) == {case['expect']!r}"])
    return Proposal("tests/test_generated_transfer.py", "\n".join(lines) + "\n")


def prepare(workspace):
    for path, expected in FROZEN.items():
        if hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != expected:
            raise RuntimeError(f"frozen input changed: {path.name}")
    shutil.copytree(ROOT / "baseline", workspace)
    shutil.copyfile(SOURCE, workspace / "measure.py")


def run(raw=None):
    doc = parse_cases(raw) if raw is not None else None
    with tempfile.TemporaryDirectory(prefix="coverage-transfer-") as temp:
        workspace = Path(temp) / "fixture"
        prepare(workspace)
        before_files = snapshot(workspace)
        baseline = measure(workspace, "measure")
        result = {"source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                  "baseline": baseline}
        if not baseline["ok"] or doc is None:
            return result
        proposal = render(doc)
        destination = validate(proposal, workspace, "measure", SOURCE.read_text(encoding="utf-8"))
        destination.write_text(proposal.content, encoding="utf-8")
        after = measure(workspace, "measure")
        failures = regressions(baseline, after)
        after_files = snapshot(workspace)
        after_files.pop(proposal.path, None)
        if after_files != before_files:
            failures.append("fixture files changed during test run")
        result.update(candidate=after, accepted=not failures, failures=failures)
        return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("case_set", choices=("baseline", "positive", "wrong"))
    args = parser.parse_args()
    raw = None
    if args.case_set != "baseline":
        with (ROOT / f"{args.case_set}.json").open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
    result = run(raw)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["baseline"]["ok"] and (raw is None or result["accepted"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
