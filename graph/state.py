from typing import Any, TypedDict


class CoverageState(TypedDict):
    workspace: str
    max_attempts: int
    attempt: int
    status: str
    reason: str
    baseline: dict[str, Any]
    current: dict[str, Any]
    proposal: dict[str, str] | None
    seen_proposals: list[str]
    failures: list[str]
    history: list[dict[str, Any]]
