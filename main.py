import os
import subprocess
import sys
from pathlib import Path


def _reexec_with_local_venv() -> None:
    venv_python = Path(__file__).parent / ".local" / "taiga-venv" / "Scripts" / "python.exe"
    if not venv_python.exists():
        return

    if Path(sys.executable).resolve() == venv_python.resolve():
        return

    result = subprocess.run([str(venv_python), *sys.argv], check=False)
    raise SystemExit(result.returncode)


_reexec_with_local_venv()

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
