import json

import pytest

import main as cli
from graph.cases import MAX_BYTES, CaseError, CaseWriter, parse_cases, render
from graph.graph import run_workflow
from graph.writers import ClaudeWriter


def case(**changes):
    return {
        "name": "heavy", "function": "shipping_cost", "args": [2], "expect": {"returns": 9}, **changes
    }


def document(*cases, **changes):
    body = {"schema_version": 1, "source": "agent-authored", "cases": list(cases) or [case()], **changes}
    return json.dumps(body).encode()


@pytest.mark.parametrize(
    "raw",
    [
        b"not json",
        b"[]",
        b"\xff",
        b"[" * 3000,
        b" " * (MAX_BYTES + 1),
        b'{"schema_version": 1, "schema_version": 1}',
        document(path="tests/x.py"),
        document(schema_version=True),
        document(schema_version=2),
        document(source="trusted"),
        document(source=[]),
        document(cases=[]),
        document(*[case(name=f"c{i}") for i in range(11)]),
        document(case(), case()),
        document(case(imports="os")),
        document(case(name="x():\n    import os")),
        document(case(name="Upper")),
        document(case(function="eval")),
        document(case(function=["shipping_cost"])),
        document(case(args=[])),
        document(case(args=["__import__('os')"])),
        document(case(args=[True])),
        document(case(args=[2, 1])),
        document(case(args=[2, True, 3])),
        document(case(args=[10**9])),
        document(case(args=[float("nan")])),
        document(case(args=[float("inf")])),
        document(case(function="discount_percent", args=[10])),
        document(case(expect={"returns": "9"})),
        document(case(expect={"raises": "BaseException"})),
        document(case(expect={"returns": 9, "raises": "ValueError"})),
    ],
)
def test_parse_rejects(raw):
    with pytest.raises(CaseError):
        parse_cases(raw)


def test_render_is_fixed_shape():
    proposal = render(parse_cases(document(case(args=[-1.5], expect={"raises": "ValueError"}))))
    assert proposal.path == "tests/test_generated_cases.py"
    assert proposal.content == (
        "import pytest\nfrom toy_pricing import shipping_cost\n\n\n"
        "def test_heavy():\n    with pytest.raises(ValueError):\n        shipping_cost(-1.5)\n"
    )


@pytest.mark.parametrize("returns, status", [(9, "improved"), (8, "stopped")])
def test_cases_go_through_the_verifier(returns, status):
    writer = CaseWriter(parse_cases(document(case(expect={"returns": returns}))))
    result = run_workflow(writer, max_attempts=1)
    assert result["status"] == status
    assert (result["current"] == result["baseline"]) is (status == "stopped")


def test_cli_rejects_invalid_file_without_running(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "run_workflow", lambda *a, **k: pytest.fail("must not run"))
    path = tmp_path / "bad.json"
    path.write_bytes(document(path="x"))
    assert cli.main(["--cases", str(path)]) == 2


def test_paid_path_needs_explicit_opt_in(monkeypatch):
    monkeypatch.setattr(cli, "run_workflow", lambda *a, **k: pytest.fail("must not run"))
    with pytest.raises(PermissionError):
        ClaudeWriter()
    with pytest.raises(SystemExit):
        cli.main(["--writer", "claude"])
