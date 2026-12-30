"""Offline contract tests. Scripted proposals say nothing about generation quality."""

import shutil

import pytest
from claude_agent_sdk import ResultMessage

from graph.graph import FIXTURE, run_workflow
from graph.validation import ProposalRejected, validate
from graph.writers import ClaudeWriter, Proposal, ScriptedWriter, WriterRequest, parse_reply
from main import DEMO_PROPOSALS


def proposal(body, name="case", imports="from toy_pricing import shipping_cost"):
    return Proposal(f"tests/test_generated_{name}.py", f"{imports}\n\ndef test_{name}():\n    {body}\n")


def toy_with_tests(tmp_path, existing_tests):
    fixture = tmp_path / "toy"
    shutil.copytree(FIXTURE, fixture, ignore=shutil.ignore_patterns("__pycache__"))
    (fixture / "tests" / "test_existing.py").write_text(existing_tests)
    return fixture


def test_retries_after_failed_test_then_accepts_improvement():
    writer = ScriptedWriter(DEMO_PROPOSALS)
    result = run_workflow(writer)

    assert result["status"] == "improved"
    assert [r["accepted"] for r in result["history"]] == [False, True]
    assert "assert 16 == 9" in writer.requests[1].failures[0]
    before, after = result["baseline"]["coverage"], result["current"]["coverage"]
    assert after["lines_covered"] > before["lines_covered"]
    assert after["branches_covered"] > before["branches_covered"]
    # The script leaves the negative-total and non-member paths uncovered.
    assert after["missing_lines"]


def test_branch_only_gain_is_accepted(tmp_path):
    fixture = toy_with_tests(
        tmp_path,
        "from toy_pricing import shipping_cost\n\ndef test_express():\n"
        "    assert shipping_cost(1, True) == 12\n"
        "    assert shipping_cost(2, True) == 16\n",
    )
    result = run_workflow(ScriptedWriter([proposal("assert shipping_cost(2) == 9")]), fixture=fixture)
    before, after = result["baseline"]["coverage"], result["current"]["coverage"]
    assert result["status"] == "improved"
    assert after["lines_covered"] == before["lines_covered"]
    assert after["branches_covered"] > before["branches_covered"]


def test_stops_when_coverage_does_not_improve():
    writer = ScriptedWriter([proposal("assert shipping_cost(1) == 5", f"same{i}") for i in range(5)])
    result = run_workflow(writer)
    assert (result["status"], result["reason"]) == ("stopped", "attempt limit reached")
    assert len(writer.requests) == 3
    assert result["current"] == result["baseline"]
    assert result["failures"] == ["no line or branch coverage improvement"]


@pytest.mark.parametrize(
    "proposals, reason",
    [
        ([], "writer returned no proposal"),
        ([proposal("assert shipping_cost(1) == 0")] * 2, "writer repeated a previous proposal"),
    ],
)
def test_stops_early(proposals, reason):
    result = run_workflow(ScriptedWriter(proposals))
    assert (result["status"], result["reason"]) == ("stopped", reason)


def test_writer_errors_are_bounded():
    class Broken:
        calls = 0

        def propose(self, request):
            self.calls += 1
            raise RuntimeError("offline")

    writer = Broken()
    result = run_workflow(writer)
    assert (result["status"], writer.calls) == ("stopped", 3)


def test_failing_baseline_never_calls_writer(tmp_path):
    fixture = toy_with_tests(tmp_path, "def test_broken():\n    assert False\n")
    writer = ScriptedWriter(DEMO_PROPOSALS)
    result = run_workflow(writer, fixture=fixture)
    assert result["status"] == "baseline_failed"
    assert writer.requests == []


def test_attempt_limit_cannot_be_raised():
    with pytest.raises(ValueError):
        run_workflow(ScriptedWriter([]), max_attempts=4)


@pytest.mark.parametrize(
    "candidate",
    [
        Proposal("tests/test_existing.py", "def test_x():\n    assert 1\n"),
        Proposal("toy_pricing.py", "def test_x():\n    assert 1\n"),
        Proposal("tests/../test_generated_x.py", "def test_x():\n    assert 1\n"),
        Proposal("tests/conftest.py", ""),
        proposal("assert 1", imports="import os"),
        proposal("assert 1", imports="from toy_pricing import shipping_cost as open"),
        proposal("open('x', 'w')"),
        proposal("__import__('os')"),
        proposal("assert shipping_cost.__globals__"),
        proposal("assert 10 ** 10 ** 10"),
        proposal("while True: pass"),
        proposal("shipping_cost = 1"),
        proposal("with open('x'): pass"),
        Proposal("tests/test_generated_x.py", "x = 1\n"),
        Proposal("tests/test_generated_x.py", "def test_x(tmp_path):\n    assert 1\n"),
        Proposal("tests/test_generated_x.py", "def test_x(:\n"),
    ],
)
def test_validation_rejects(candidate, tmp_path):
    fixture = toy_with_tests(tmp_path, "")
    source = (fixture / "toy_pricing.py").read_text()
    with pytest.raises(ProposalRejected):
        validate(candidate, fixture, "toy_pricing", source)


def test_claude_writer_boundary_with_fake_query():
    seen = {}

    async def fake_query(*, prompt, options):
        seen.update(prompt=prompt, options=options)
        yield ResultMessage(
            subtype="success", duration_ms=0, duration_api_ms=0, is_error=False,
            num_turns=1, session_id="fake",
            result='```json\n{"path": "tests/test_generated_a.py", "content": "x"}\n```',
        )

    request = WriterRequest("toy_pricing", "src", "tests", [1], [], [], 1)
    assert ClaudeWriter(fake_query).propose(request) == Proposal("tests/test_generated_a.py", "x")
    assert seen["options"].max_budget_usd == 0.50
    assert seen["options"].tools == []
    assert "toy_pricing" in seen["prompt"]


@pytest.mark.parametrize("reply", ["not json", "[]", '{"path": 1, "content": "x"}'])
def test_parse_reply_rejects(reply):
    with pytest.raises(ValueError):
        parse_reply(reply)
