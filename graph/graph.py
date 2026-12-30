import shutil
import tempfile
from pathlib import Path
from typing import Literal

from langgraph.graph import END, StateGraph

from graph.nodes import auditor, make_writer_node, verifier
from graph.state import CoverageState
from graph.writers import ProposalWriter


FIXTURE = Path(__file__).resolve().parent.parent / "fixtures" / "toy_pricing"
ATTEMPT_LIMIT = 3


def route(state: CoverageState) -> Literal["writer", "end"]:
    return "writer" if state["status"] == "running" else "end"


def build_graph(writer: ProposalWriter):
    graph = StateGraph(CoverageState)
    graph.add_node("auditor", auditor)
    graph.add_node("writer", make_writer_node(writer))
    graph.add_node("verifier", verifier)
    graph.set_entry_point("auditor")
    edges = {"writer": "writer", "end": END}
    graph.add_conditional_edges("auditor", route, edges)
    graph.add_edge("writer", "verifier")
    graph.add_conditional_edges("verifier", route, edges)
    return graph.compile()


def run_workflow(
    writer: ProposalWriter, max_attempts: int = ATTEMPT_LIMIT, fixture: Path = FIXTURE
) -> CoverageState:
    """Run against a temporary copy of a toy fixture; the copy is removed afterwards.

    `fixture` exists for tests and must contain toy_pricing.py and tests/.
    """
    if not 1 <= max_attempts <= ATTEMPT_LIMIT:
        raise ValueError(f"max_attempts must be between 1 and {ATTEMPT_LIMIT}")
    with tempfile.TemporaryDirectory(prefix="coverage-agent-") as temp_dir:
        workspace = Path(temp_dir) / "toy"
        shutil.copytree(fixture, workspace, ignore=shutil.ignore_patterns("__pycache__"))
        state: CoverageState = {
            "workspace": str(workspace), "max_attempts": max_attempts, "attempt": 0,
            "status": "running", "reason": "", "baseline": {}, "current": {},
            "proposal": None, "seen_proposals": [], "failures": [], "history": [],
        }
        return build_graph(writer).invoke(state)
