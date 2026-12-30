"""Allowlist checks applied to a proposal before it is written or executed.

This narrows what generated test code can express. It is not an OS sandbox.
"""

import ast
import re
from pathlib import Path

from graph.writers import Proposal


PATH_PATTERN = re.compile(r"tests/test_generated_[a-z0-9_]{1,40}\.py")
MAX_CONTENT_CHARS = 8_000
EXCEPTIONS = {"ValueError", "TypeError", "KeyError", "ZeroDivisionError"}
PYTEST_HELPERS = {"raises", "approx"}

PLAIN_NODES = (
    ast.Assert, ast.Expr, ast.Constant, ast.Compare, ast.UnaryOp, ast.USub,
    ast.Not, ast.List, ast.Tuple, ast.Dict, ast.Load,
    ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Is, ast.IsNot,
    ast.In, ast.NotIn,
)


class ProposalRejected(ValueError):
    pass


def validate(proposal: Proposal, workspace: Path, module_name: str, module_source: str) -> Path:
    """Return the destination path, or raise ProposalRejected."""
    if not PATH_PATTERN.fullmatch(proposal.path):
        raise ProposalRejected(f"path not allowed: {proposal.path!r}")
    destination = workspace / proposal.path
    if destination.exists():
        raise ProposalRejected(f"path already exists: {proposal.path}")
    if len(proposal.content) > MAX_CONTENT_CHARS:
        raise ProposalRejected("content too large")
    try:
        tree = ast.parse(proposal.content)
    except (SyntaxError, ValueError) as error:
        raise ProposalRejected(f"content does not parse: {error}") from error

    functions = {
        node.name
        for node in ast.parse(module_source).body
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
    }
    imported: set[str] = set()
    tests: list[ast.FunctionDef] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            if [(a.name, a.asname) for a in node.names] != [("pytest", None)]:
                raise ProposalRejected("only 'import pytest' is allowed")
        elif isinstance(node, ast.ImportFrom):
            if node.module != module_name or node.level:
                raise ProposalRejected(f"import from {node.module!r} is not allowed")
            for alias in node.names:
                if alias.asname or alias.name not in functions:
                    raise ProposalRejected(f"import of {alias.name!r} is not allowed")
                imported.add(alias.name)
        elif isinstance(node, ast.FunctionDef):
            tests.append(node)
        else:
            raise ProposalRejected(f"top-level {type(node).__name__} is not allowed")

    if not tests:
        raise ProposalRejected("no test functions")
    if len({test.name for test in tests}) != len(tests):
        raise ProposalRejected("duplicate test names")
    for test in tests:
        _check_test(test, imported)
    return destination


def _check_test(test: ast.FunctionDef, imported: set[str]) -> None:
    arguments = test.args
    if not test.name.startswith("test_"):
        raise ProposalRejected(f"function {test.name!r} is not a test")
    if (
        test.decorator_list or test.returns or getattr(test, "type_params", [])
        or arguments.args or arguments.posonlyargs or arguments.kwonlyargs
        or arguments.vararg or arguments.kwarg
    ):
        raise ProposalRejected(f"{test.name}: decorators, arguments and annotations are not allowed")

    local_names: set[str] = set()
    for statement in test.body:
        _check_node(statement, imported, local_names)


def _is_pytest_call(node: ast.AST, names: set[str]) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "pytest"
        and node.func.attr in names
    )


def _check_node(node: ast.AST, imported: set[str], local_names: set[str]) -> None:
    if isinstance(node, ast.Assign):
        _check_node(node.value, imported, local_names)
        for target in node.targets:
            if (
                not isinstance(target, ast.Name)
                or target.id.startswith("_")
                or target.id in imported | EXCEPTIONS | {"pytest"}
            ):
                raise ProposalRejected("assignment target is not allowed")
            local_names.add(target.id)
    elif isinstance(node, ast.Name):
        if node.id not in local_names | EXCEPTIONS:
            raise ProposalRejected(f"name {node.id!r} is not allowed")
    elif isinstance(node, ast.Call):
        direct = isinstance(node.func, ast.Name) and node.func.id in imported
        if not (direct or _is_pytest_call(node, PYTEST_HELPERS)):
            raise ProposalRejected("call target is not allowed")
        for argument in node.args:
            _check_node(argument, imported, local_names)
        for keyword in node.keywords:
            _check_node(keyword.value, imported, local_names)
    elif isinstance(node, ast.With):
        for item in node.items:
            if item.optional_vars or not _is_pytest_call(item.context_expr, {"raises"}):
                raise ProposalRejected("only 'with pytest.raises(...)' is allowed")
            _check_node(item.context_expr, imported, local_names)
        for statement in node.body:
            _check_node(statement, imported, local_names)
    elif isinstance(node, PLAIN_NODES):
        for child in ast.iter_child_nodes(node):
            _check_node(child, imported, local_names)
    else:
        raise ProposalRejected(f"{type(node).__name__} is not allowed")
