from typing import TypedDict


class CoverageState(TypedDict):
    repo_path: str
    target_modules: list[str]
    current_module: str
    coverage_before: float
    coverage_after: float
    failures: list[str]
    retry_count: int
