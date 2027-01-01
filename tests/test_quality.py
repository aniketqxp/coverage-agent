"""Checks for the fixed behavioral mutation experiment."""
import copy
import hashlib
import pytest

from graph.measure import regressions
from transfer.experiment import FROZEN, ROOT, SOURCE, parse_cases
from transfer.quality import MUTANTS, classify, mutate


def test_each_mutant_changes_behavior_on_a_contract_witness():
    cases = {case["name"]: case for case in parse_cases((ROOT / "positive.json").read_bytes())["cases"]}
    witnesses = {
        "ignore_candidate_failure": cases["candidate_failure"],
        "reverse_lost_lines": cases["lost_coverage"],
        "reverse_lost_branches": cases["lost_coverage"],
        "require_both_gains": cases["line_gain"],
    }
    missing = copy.deepcopy(cases["line_gain"])
    missing["after"]["tests"] = {}
    witnesses["ignore_baseline_test_regression"] = missing
    source = SOURCE.read_text(encoding="utf-8")
    assert hashlib.sha256(source.encode("utf-8")).hexdigest() == FROZEN[SOURCE]
    assert set(witnesses) == set(MUTANTS)
    for name, witness in witnesses.items():
        namespace = {}
        exec(compile(mutate(source, name), "<fixed-mutant>", "exec"), namespace)
        before, after = witness["before"], witness["after"]
        assert namespace["regressions"](before, after) != regressions(before, after), name


def test_mutation_anchors_fail_closed():
    source = SOURCE.read_text(encoding="utf-8")
    for name, (old, _) in MUTANTS.items():
        with pytest.raises(RuntimeError):
            mutate(source.replace(old, ""), name)
        with pytest.raises(RuntimeError):
            mutate(source + "\n" + old, name)


def test_only_complete_assertion_failures_count_as_detection():
    success = b'<testsuite><testcase name="test_a"/></testsuite>'
    failure = b'<testsuite><testcase name="test_a"><failure>AssertionError: value</failure></testcase></testsuite>'
    crash = b'<testsuite><testcase name="test_a"><error>RuntimeError</error></testcase></testsuite>'
    assert classify(0, success, {"test_a"})["status"] == "survived"
    assert classify(1, failure, {"test_a"})["status"] == "detected"
    assert classify(1, crash, {"test_a"})["status"] == "invalid"
    assert classify(1, failure, {"test_a", "test_b"})["status"] == "invalid"
    assert classify(2, failure, {"test_a"})["status"] == "invalid"
    assert classify(1, None, {"test_a"})["status"] == "invalid"
