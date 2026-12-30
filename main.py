import argparse
from pathlib import Path

from graph.cases import CaseError, CaseWriter
from graph.graph import ATTEMPT_LIMIT, run_workflow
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
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--writer", choices=["scripted", "claude"], default="scripted",
        help="'scripted' (default) is offline; 'claude' calls a paid API",
    )
    source.add_argument("--cases", type=Path, help="JSON test cases (offline, data only)")
    parser.add_argument(
        "--allow-paid-api", action="store_true", help="required with --writer claude",
    )
    args = parser.parse_args(argv)
    if args.writer == "claude" and not args.allow_paid_api:
        parser.error("--writer claude makes paid API calls; add --allow-paid-api")

    attempts = ATTEMPT_LIMIT
    if args.cases:
        try:
            writer = CaseWriter.from_file(args.cases)
        except (CaseError, OSError) as error:
            print(f"rejected before execution: {error}")
            return 2
        attempts = 1
        label = f"json cases ({writer.source}, declared by the file; toy module only)"
    elif args.writer == "claude":
        writer, label = ClaudeWriter(allow_paid_api=True), "claude"
    else:
        writer, label = ScriptedWriter(DEMO_PROPOSALS), "scripted"

    result = run_workflow(writer, max_attempts=attempts)

    print(f"writer: {label}")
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
