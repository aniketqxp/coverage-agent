from typing import Literal

from langgraph.graph import END, StateGraph

from graph.nodes import auditor, verifier, writer
from graph.state import CoverageState


def route_after_verifier(state: CoverageState) -> Literal["writer", "end"]:
    if state["failures"] and state["retry_count"] < 3:
        return "writer"
    return "end"


def build_graph():
    graph = StateGraph(CoverageState)

    graph.add_node("auditor", auditor)
    graph.add_node("writer", writer)
    graph.add_node("verifier", verifier)

    graph.set_entry_point("auditor")
    graph.add_edge("auditor", "writer")
    graph.add_edge("writer", "verifier")
    graph.add_conditional_edges(
        "verifier",
        route_after_verifier,
        {
            "writer": "writer",
            "end": END,
        },
    )

    return graph.compile()
