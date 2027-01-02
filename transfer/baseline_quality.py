"""Standalone offline diagnostic for tests/test_baseline_regression.py vs current graph/measure.py.

Reuses transfer.quality.MUTANTS, mutate, and classify without altering the archived
frozen 0/5, 2/5, 4/5 experiment in transfer/quality.py.
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from graph.measure import ENV_KEYS, TIMEOUT_SECONDS
from transfer.quality import MUTANTS, classify, mutate

ROOT = Path(__file__).resolve().parent.parent
CURRENT_SOURCE = ROOT / "graph" / "measure.py"
FROZEN_SOURCE = ROOT / "transfer" / "frozen" / "measure.py"
TEST_FILE = ROOT / "tests" / "test_baseline_regression.py"


def lf_sha256(path: Path) -> str:
    """Return SHA-256 hex digest of a file with CRLF normalized to LF."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def collect_test_names(test_file: Path = TEST_FILE) -> list[str]:
    """Collect pytest node names from the target test file in a clean config."""
    with tempfile.TemporaryDirectory(prefix="baseline-collect-") as temp:
        config = Path(temp) / "pytest.ini"
        config.write_text("[pytest]\n", encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable, "-m", "pytest", str(test_file),
                "-c", str(config), "--rootdir", str(ROOT), "--noconftest",
                "-p", "no:cacheprovider", "--collect-only", "-q",
            ],
            cwd=ROOT, capture_output=True, text=True,
            timeout=TIMEOUT_SECONDS, check=True,
        )
    names = [
        line.strip().split("::")[-1]
        for line in result.stdout.splitlines()
        if "::" in line
    ]
    if not names or len(names) != len(set(names)):
        raise RuntimeError(f"invalid collected test list: {names!r}")
    return names


def replay_variant(name: str, expected_names: set[str],
                   source_path: Path = CURRENT_SOURCE,
                   test_file: Path = TEST_FILE) -> dict:
    """Run the focused test file against original or one fixed mutant in a temp copy."""
    with tempfile.TemporaryDirectory(prefix="baseline-quality-") as temp:
        workspace = Path(temp)
        (workspace / "graph").mkdir()
        (workspace / "tests").mkdir()
        (workspace / "graph" / "__init__.py").write_text("", encoding="utf-8")
        source = source_path.read_text(encoding="utf-8")
        (workspace / "graph" / "measure.py").write_text(mutate(source, name), encoding="utf-8")
        shutil.copyfile(test_file, workspace / "tests" / test_file.name)
        config = workspace / "pytest.ini"
        config.write_text("[pytest]\n", encoding="utf-8")
        report = workspace / "junit.xml"
        env = {key: os.environ[key] for key in ENV_KEYS if key in os.environ}
        env.update(
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=str(workspace),
        )
        command = [
            sys.executable, "-m", "pytest", f"tests/{test_file.name}",
            "-c", str(config), "--rootdir", str(workspace), "--noconftest",
            "-p", "no:cacheprovider", f"--junitxml={report}", "-q",
        ]
        try:
            result = subprocess.run(
                command, cwd=workspace, env=env, capture_output=True,
                text=True, timeout=TIMEOUT_SECONDS, check=False,
            )
        except subprocess.TimeoutExpired:
            return {"returncode": None, "status": "invalid", "tests": {}}
        data = report.read_bytes() if report.exists() else None
        classified = classify(result.returncode, data, expected_names)
        classified["returncode"] = result.returncode
        return classified


def summarize(results: dict[str, dict]) -> dict:
    """Summarize mutant replay statuses; requires original to survive and zero invalids."""
    if results["original"]["status"] != "survived":
        raise RuntimeError(f"original did not pass cleanly: {results['original']['status']}")
    mutant_results = {name: results[name] for name in MUTANTS}
    detected = sum(1 for row in mutant_results.values() if row["status"] == "detected")
    survived = sum(1 for row in mutant_results.values() if row["status"] == "survived")
    invalid = sum(1 for row in results.values() if row["status"] == "invalid")
    if invalid:
        raise RuntimeError(f"replay encountered {invalid} invalid run(s)")
    return {
        "detected": detected,
        "survived": survived,
        "invalid": invalid,
        "total_mutants": len(mutant_results),
        "score": f"{detected}/{len(mutant_results)}",
    }


def run_diagnostic() -> dict:
    expected = collect_test_names()
    expected_set = set(expected)
    results = {name: replay_variant(name, expected_set) for name in ("original", *MUTANTS)}
    summary = summarize(results)
    pytest_version = subprocess.run(
        [sys.executable, "-m", "pytest", "--version"],
        capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=True,
    ).stdout.strip()
    return {
        "scope": (
            "Same-author diagnostic: five fixed transfer.quality.MUTANTS applied to "
            "current graph/measure.py and tested with tests/test_baseline_regression.py alone. "
            "Separate from the archived frozen 0/5, 2/5, 4/5 experiment; not a generalized "
            "mutation score or production acceptance gate."
        ),
        "classification_rule": (
            "Reuses transfer.quality.classify: detection requires complete expected "
            "collection, >=1 AssertionError failure, zero errors/skips, and exit code 1 "
            "(exit code 0 when all pass); anything else is invalid."
        ),
        "source": {
            "path": "graph/measure.py",
            "lf_sha256": lf_sha256(CURRENT_SOURCE),
        },
        "frozen_archive": {
            "path": "transfer/frozen/measure.py",
            "lf_sha256": lf_sha256(FROZEN_SOURCE),
        },
        "test_file": {
            "path": "tests/test_baseline_regression.py",
            "lf_sha256": lf_sha256(TEST_FILE),
            "expected_tests": expected,
        },
        "runtime": {
            "python": platform.python_version(),
            "pytest": pytest_version,
        },
        "summary": summary,
        "results": results,
    }


def main() -> None:
    print(json.dumps(run_diagnostic(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
