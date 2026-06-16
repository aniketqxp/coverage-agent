from graph.state import CoverageState


def auditor(state: CoverageState) -> CoverageState:
    print("Auditor: would run pytest --cov and identify modules below threshold")
    return state


def writer(state: CoverageState) -> CoverageState:
    print(f"Writer: would call Claude Agent SDK for module {state['current_module']}")
    return state


def verifier(state: CoverageState) -> CoverageState:
    print("Verifier: would re-run pytest --cov and check coverage delta")
    return state
