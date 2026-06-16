from graph.graph import build_graph
from graph.state import CoverageState


def main() -> None:
    state: CoverageState = {
        "repo_path": "dummy-repo",
        "target_modules": ["dummy.module"],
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
