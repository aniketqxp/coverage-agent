"""Equivalence tests for candidate evaluation and rollback in graph.nodes."""

import shutil
from pathlib import Path

import pytest

from graph.graph import FIXTURE
from graph.nodes import _try_candidate, evaluate_candidate, snapshot
from graph.writers import Proposal


def _copy_fixture(tmp_path: Path) -> Path:
    workspace = tmp_path / "toy"
    shutil.copytree(FIXTURE, workspace, ignore=shutil.ignore_patterns("__pycache__"))
    return workspace


def _baseline() -> dict:
    return {
        "ok": True,
        "error": "",
        "tests": {"tests.test_existing::test_a": "passed"},
        "coverage": {
            "lines_covered": 1,
            "lines_total": 2,
            "branches_covered": 0,
            "branches_total": 2,
            "executed_lines": [1],
            "executed_branches": [],
        },
    }


def _improved() -> dict:
    return {
        "ok": True,
        "error": "",
        "tests": {"tests.test_existing::test_a": "passed"},
        "coverage": {
            "lines_covered": 2,
            "lines_total": 2,
            "branches_covered": 1,
            "branches_total": 2,
            "executed_lines": [1, 2],
            "executed_branches": [[1, 2]],
        },
    }


def test_evaluate_candidate_accepts_and_keeps_file(monkeypatch, tmp_path):
    workspace = _copy_fixture(tmp_path)
    proposal = Proposal("tests/test_generated_ok.py", "def test_ok():\n    assert 1\n")
    destination = workspace / proposal.path
    improved = _improved()
    monkeypatch.setattr("graph.nodes.measure", lambda ws, mod: improved)

    after, failures, accepted = evaluate_candidate(workspace, "toy_pricing", _baseline(), proposal, destination)
    assert (after, failures, accepted) == (improved, [], True)
    assert destination.exists()


@pytest.mark.parametrize("rollback_on_reject", [True, False])
def test_evaluate_candidate_rollback_mode_on_rejection(monkeypatch, tmp_path, rollback_on_reject):
    workspace = _copy_fixture(tmp_path)
    proposal = Proposal("tests/test_generated_same.py", "def test_same():\n    assert 1\n")
    destination = workspace / proposal.path
    baseline = _baseline()
    monkeypatch.setattr("graph.nodes.measure", lambda ws, mod: baseline)

    after, failures, accepted = evaluate_candidate(
        workspace, "toy_pricing", baseline, proposal, destination, rollback_on_reject=rollback_on_reject
    )
    assert after == baseline
    assert accepted is False
    assert failures == ["no line or branch coverage improvement"]
    assert destination.exists() is (not rollback_on_reject)


def test_evaluate_candidate_rolls_back_when_measure_raises(monkeypatch, tmp_path):
    workspace = _copy_fixture(tmp_path)
    proposal = Proposal("tests/test_generated_boom.py", "def test_boom():\n    assert 1\n")
    destination = workspace / proposal.path

    def boom(ws, mod):
        assert destination.exists()
        raise RuntimeError("measure failed")

    monkeypatch.setattr("graph.nodes.measure", boom)
    with pytest.raises(RuntimeError, match="measure failed"):
        evaluate_candidate(workspace, "toy_pricing", _baseline(), proposal, destination)
    assert not destination.exists()


def test_evaluate_candidate_detects_fixture_mutation_with_custom_message(monkeypatch, tmp_path):
    workspace = _copy_fixture(tmp_path)
    before_files = snapshot(workspace)
    proposal = Proposal("tests/test_generated_mut.py", "def test_mut():\n    assert 1\n")
    destination = workspace / proposal.path
    improved = _improved()

    def mutate_and_measure(ws, mod):
        (ws / "toy_pricing.py").write_text("# mutated\n", encoding="utf-8")
        return improved

    monkeypatch.setattr("graph.nodes.measure", mutate_and_measure)
    _, failures, accepted = evaluate_candidate(
        workspace,
        "toy_pricing",
        _baseline(),
        proposal,
        destination,
        before_files,
        rollback_on_reject=True,
        mutation_error="custom mutation message",
    )
    assert accepted is False
    assert failures == ["custom mutation message"]
    assert not destination.exists()


def test_try_candidate_validation_rejection_leaves_workspace_untouched(tmp_path):
    workspace = _copy_fixture(tmp_path)
    before_files = snapshot(workspace)
    current = _baseline()
    bad = Proposal("tests/test_existing.py", "def test_x():\n    assert 1\n")

    failures, result_current = _try_candidate(workspace, current, current, bad)
    assert failures and failures[0].startswith("rejected: ")
    assert result_current is current
    assert snapshot(workspace) == before_files
