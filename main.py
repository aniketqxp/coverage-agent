import argparse

from graph.graph import run_workflow
from graph.writers import ClaudeWriter, Proposal, ScriptedWriter


# Hand-written proposals for the offline run: a wrong assertion, then a correct file.
DEMO_PROPOSALS = [
    Proposal(
        "tests/test_generated_shipping.py",
        "from toy_pricing import shipping_cost\n\n\n"
        "def test_heavy_express():\n"
        "    assert shipping_cost(3, express=True) == 9\n",
    ),
    Proposal(
        "tests/test_generated_pricing.py",
        "import pytest\n"
        "from toy_pricing import discount_percent, shipping_cost\n\n\n"
        "def test_heavy_express():\n"
        "    assert shipping_cost(3, express=True) == 16\n\n\n"
        "def test_rejects_zero_weight():\n"
        "    with pytest.raises(ValueError):\n"
        "        shipping_cost(0)\n\n\n"
        "def test_member_discounts():\n"
        "    assert discount_percent(100, True) == 15\n"
        "    assert discount_percent(10, True) == 5\n",
    ),
]


def _format(coverage: dict) -> str:
    return (
        f"lines {coverage['lines_covered']}/{coverage['lines_total']}, "
        f"branches {coverage['branches_covered']}/{coverage['branches_total']}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Coverage loop on the bundled toy module.")
    parser.add_argument(
        "--writer", choices=["scripted", "claude"], default="scripted",
        help="'scripted' (default) is offline; 'claude' calls a paid API",
    )
    args = parser.parse_args(argv)
    writer = ClaudeWriter() if args.writer == "claude" else ScriptedWriter(DEMO_PROPOSALS)

    result = run_workflow(writer)

    print(f"writer: {args.writer}")
    if result["baseline"].get("coverage"):
        print(f"before: {_format(result['baseline']['coverage'])}")
    for record in result["history"]:
        verdict = "accepted" if record["accepted"] else f"discarded {record['failures']}"
        print(f"attempt {record['attempt']}: {record['path']}: {verdict}")
    if result["current"].get("coverage"):
        print(f"after:  {_format(result['current']['coverage'])}")
    print(f"status: {result['status']} ({result['reason']})")
    return 0 if result["status"] in {"improved", "nothing_to_do"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
