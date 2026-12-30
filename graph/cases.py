"""Data-only proposals: JSON test cases for the toy functions, rendered by trusted code.

The input cannot name a path, an import or any Python syntax.
"""

import json
import re
from pathlib import Path
from typing import Any

from graph.writers import Proposal, WriterRequest


SCHEMA_VERSION = 1
MAX_BYTES = 4_096
MAX_CASES = 10
MAX_MAGNITUDE = 1_000_000
SOURCES = {"agent-authored", "human-authored"}
NAME_PATTERN = re.compile(r"[a-z0-9_]{1,40}")
OUTPUT_PATH = "tests/test_generated_cases.py"
# function -> (parameter kinds, number of required parameters)
FUNCTIONS = {
    "shipping_cost": (("number", "bool"), 1),
    "discount_percent": (("number", "bool"), 2),
}


class CaseError(ValueError):
    pass


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise CaseError("duplicate JSON key")
    return dict(pairs)


def _keys(value: Any, expected: set[str], label: str) -> None:
    if not isinstance(value, dict) or set(value) != expected:
        raise CaseError(f"{label} must be an object with exactly the keys {sorted(expected)}")


def _is_kind(value: Any, kind: str) -> bool:
    if kind == "bool":
        return type(value) is bool
    # type() excludes bool; the range comparison is False for NaN and infinity.
    return type(value) in (int, float) and -MAX_MAGNITUDE <= value <= MAX_MAGNITUDE


def parse_cases(raw: bytes) -> dict[str, Any]:
    """Return the validated document, or raise CaseError."""
    if len(raw) > MAX_BYTES:
        raise CaseError(f"input exceeds {MAX_BYTES} bytes")
    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
    except CaseError:
        raise
    except (ValueError, RecursionError) as error:
        raise CaseError(f"invalid JSON: {type(error).__name__}") from error

    _keys(document, {"schema_version", "source", "cases"}, "document")
    version = document["schema_version"]
    if type(version) is not int or version != SCHEMA_VERSION:
        raise CaseError(f"schema_version must be {SCHEMA_VERSION}")
    if not isinstance(document["source"], str) or document["source"] not in SOURCES:
        raise CaseError(f"source must be one of {sorted(SOURCES)}")
    cases = document["cases"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= MAX_CASES:
        raise CaseError(f"cases must be a list of 1 to {MAX_CASES} items")

    names: set[str] = set()
    for index, case in enumerate(cases):
        _check_case(case, f"cases[{index}]")
        if case["name"] in names:
            raise CaseError(f"cases[{index}]: duplicate name")
        names.add(case["name"])
    return document


def _check_case(case: Any, label: str) -> None:
    _keys(case, {"name", "function", "args", "expect"}, label)
    if not isinstance(case["name"], str) or not NAME_PATTERN.fullmatch(case["name"]):
        raise CaseError(f"{label}: name must match {NAME_PATTERN.pattern}")
    function = case["function"]
    if not isinstance(function, str) or function not in FUNCTIONS:
        raise CaseError(f"{label}: function must be one of {sorted(FUNCTIONS)}")
    kinds, required = FUNCTIONS[function]
    args = case["args"]
    if not isinstance(args, list) or not required <= len(args) <= len(kinds):
        raise CaseError(f"{label}: wrong number of args for {function}")
    if not all(_is_kind(value, kind) for value, kind in zip(args, kinds)):
        raise CaseError(f"{label}: args must have types {list(kinds)} within range")

    expect = case["expect"]
    if isinstance(expect, dict) and set(expect) == {"raises"}:
        if expect["raises"] != "ValueError":
            raise CaseError(f"{label}: only ValueError can be expected")
    else:
        _keys(expect, {"returns"}, f"{label}.expect")
        if not _is_kind(expect["returns"], "number"):
            raise CaseError(f"{label}: returns must be a number within range")


def render(document: dict[str, Any]) -> Proposal:
    """Render a document returned by parse_cases into one pytest file."""
    cases = document["cases"]
    functions = sorted({case["function"] for case in cases})
    lines = [f"from toy_pricing import {', '.join(functions)}"]
    if any("raises" in case["expect"] for case in cases):
        lines.insert(0, "import pytest")
    for case in cases:
        call = f"{case['function']}({', '.join(repr(value) for value in case['args'])})"
        lines += ["", "", f"def test_{case['name']}():"]
        if "raises" in case["expect"]:
            lines += ["    with pytest.raises(ValueError):", f"        {call}"]
        else:
            lines.append(f"    assert {call} == {case['expect']['returns']!r}")
    return Proposal(OUTPUT_PATH, "\n".join(lines) + "\n")


class CaseWriter:
    """Offers one rendered JSON document once."""

    def __init__(self, document: dict[str, Any]) -> None:
        self.source = document["source"]
        self._proposal: Proposal | None = render(document)

    @classmethod
    def from_file(cls, path: Path) -> "CaseWriter":
        if not path.is_file():
            raise CaseError("cases path is not a file")
        with path.open("rb") as stream:
            return cls(parse_cases(stream.read(MAX_BYTES + 1)))

    def propose(self, request: WriterRequest) -> Proposal | None:
        proposal, self._proposal = self._proposal, None
        return proposal
