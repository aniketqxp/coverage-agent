"""Test proposal writers. A writer returns data; it never touches the filesystem."""

import asyncio
import json
from dataclasses import dataclass
from typing import Any, Callable, Protocol, Sequence


MAX_BUDGET_USD = 0.50


@dataclass(frozen=True)
class Proposal:
    path: str
    content: str


@dataclass(frozen=True)
class WriterRequest:
    module_name: str
    module_source: str
    existing_tests: str
    missing_lines: list[int]
    missing_branches: list[list[int]]
    failures: list[str]
    attempt: int


class ProposalWriter(Protocol):
    def propose(self, request: WriterRequest) -> Proposal | None:
        """Return one new test file, or None when there is nothing to propose."""


class ScriptedWriter:
    """Replays fixed proposals in order. Offline contract double, not a generator."""

    def __init__(self, proposals: Sequence[Proposal]) -> None:
        self._proposals = list(proposals)
        self.requests: list[WriterRequest] = []

    def propose(self, request: WriterRequest) -> Proposal | None:
        self.requests.append(request)
        index = len(self.requests) - 1
        return self._proposals[index] if index < len(self._proposals) else None


def build_prompt(request: WriterRequest) -> str:
    return f"""Write one new pytest file that covers more of the module `{request.module_name}`.

Reply with a JSON object only: {{"path": "tests/test_generated_<name>.py", "content": "<file text>"}}

Constraints (anything else is rejected before execution):
- Imports: `import pytest` and `from {request.module_name} import <public names>`.
- Only undecorated, argument-free `test_*` functions.
- Inside them: assignments, asserts, calls to the imported functions,
  `pytest.approx`, and `with pytest.raises(...)`. No loops or arithmetic.

Module source:
{request.module_source}

Existing tests (do not repeat or modify):
{request.existing_tests}

Uncovered lines: {request.missing_lines}
Uncovered branches [from_line, to_line]: {request.missing_branches}
Failures from the previous attempt: {request.failures}
"""


def parse_reply(text: str) -> Proposal:
    body = text.strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[-1].rsplit("```", 1)[0]
    data = json.loads(body)
    if not isinstance(data, dict) or set(data) != {"path", "content"}:
        raise ValueError("reply must be an object with exactly 'path' and 'content'")
    if not all(isinstance(value, str) for value in data.values()):
        raise ValueError("'path' and 'content' must be strings")
    return Proposal(data["path"], data["content"])


class ClaudeWriter:
    """Generation through claude_agent_sdk.query(). Calls a paid API."""

    def __init__(
        self, query_fn: Callable[..., Any] | None = None, *, allow_paid_api: bool = False
    ) -> None:
        if query_fn is None and allow_paid_api is not True:
            raise PermissionError("the Agent SDK path is paid; pass allow_paid_api=True")
        self._query_fn = query_fn

    def propose(self, request: WriterRequest) -> Proposal | None:
        return asyncio.run(self._propose(request))

    async def _propose(self, request: WriterRequest) -> Proposal | None:
        from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

        options = ClaudeAgentOptions(
            tools=[],
            strict_mcp_config=True,
            setting_sources=[],
            max_turns=1,
            max_budget_usd=MAX_BUDGET_USD,
        )
        query_fn = self._query_fn or query
        reply: str | None = None
        async for message in query_fn(prompt=build_prompt(request), options=options):
            if isinstance(message, ResultMessage):
                if message.is_error:
                    raise RuntimeError(f"generation failed: {message.subtype}")
                reply = message.result
        return parse_reply(reply) if reply else None
