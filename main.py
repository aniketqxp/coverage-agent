import os

from graph.graph import build_graph
from graph.state import CoverageState


def main() -> None:
    os.environ.setdefault(
        "COVERAGE_AGENT_PYTEST_ARGS",
        "tests/unit/auth/test_backends.py",
    )
    state: CoverageState = {
        "repo_path": r"D:\Desktop\coverage-agent\.local\taiga-back",
        "target_modules": [],
        "current_module": "dummy.module",
        "coverage_before": 0.0,
        "coverage_after": 0.0,
        "failures": [],
        "retry_count": 0,
    }

    app = build_graph()
    result = app.invoke(state)
    print(result)


if __name__ == "__main__":
    main()
