import hashlib
from pathlib import Path

from graph.measure import measure, regressions
from graph.state import CoverageState
from graph.validation import ProposalRejected, validate
from graph.writers import Proposal, ProposalWriter, WriterRequest


MODULE_NAME = "toy_pricing"


def snapshot(workspace: Path) -> dict[str, str]:
    return {
        path.relative_to(workspace).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(workspace.rglob("*.py"))
    }


def auditor(state: CoverageState) -> CoverageState:
    baseline = measure(Path(state["workspace"]), MODULE_NAME)
    if not baseline["ok"]:
        return {**state, "baseline": baseline, "status": "baseline_failed", "reason": baseline["error"]}
    coverage = baseline["coverage"]
    status, reason = "running", ""
    if not coverage["missing_lines"] and not coverage["missing_branches"]:
        status, reason = "nothing_to_do", "module is fully covered"
    return {**state, "baseline": baseline, "current": baseline, "status": status, "reason": reason}


def make_writer_node(writer: ProposalWriter):
    def writer_node(state: CoverageState) -> CoverageState:
        workspace = Path(state["workspace"])
        attempt = state["attempt"] + 1
        coverage = state["baseline"]["coverage"]
        request = WriterRequest(
            module_name=MODULE_NAME,
            module_source=(workspace / f"{MODULE_NAME}.py").read_text(encoding="utf-8"),
            existing_tests="\n".join(
                p.read_text(encoding="utf-8") for p in sorted((workspace / "tests").glob("*.py"))
            ),
            missing_lines=coverage["missing_lines"],
            missing_branches=coverage["missing_branches"],
            failures=state["failures"],
            attempt=attempt,
        )
        try:
            proposal = writer.propose(request)
        except Exception as error:  # the writer is a plugin boundary
            return {
                **state, "attempt": attempt, "proposal": None,
                "failures": [f"writer error: {type(error).__name__}: {error}"],
            }
        data = None if proposal is None else {"path": proposal.path, "content": proposal.content}
        return {**state, "attempt": attempt, "proposal": data, "failures": []}

    return writer_node


def verifier(state: CoverageState) -> CoverageState:
    workspace = Path(state["workspace"])
    data = state["proposal"]
    seen = state["seen_proposals"]
    current = state["current"]
    stop = ""

    if data is None:
        if state["failures"]:  # writer raised; retry within the attempt limit
            failures = state["failures"]
        else:
            stop = "writer returned no proposal"
            failures = [stop]
    else:
        digest = hashlib.sha256(f"{data['path']}\0{data['content']}".encode("utf-8", "replace")).hexdigest()
        if digest in seen:
            stop = "writer repeated a previous proposal"
            failures = [stop]
        else:
            seen = [*seen, digest]
            failures, current = _try_candidate(workspace, state["baseline"], current, Proposal(**data))

    record = {
        "attempt": state["attempt"],
        "path": data["path"] if data else None,
        "accepted": not failures,
        "failures": failures,
    }
    if not failures:
        status, reason = "improved", "candidate passed all checks"
    elif stop:
        status, reason = "stopped", stop
    elif state["attempt"] >= state["max_attempts"]:
        status, reason = "stopped", "attempt limit reached"
    else:
        status, reason = "running", ""
    return {
        **state, "current": current, "seen_proposals": seen, "failures": failures,
        "history": [*state["history"], record], "status": status, "reason": reason,
    }


def _try_candidate(workspace: Path, baseline: dict, current: dict, proposal: Proposal):
    """Write and measure one candidate file; delete it unless accepted."""
    source = (workspace / f"{MODULE_NAME}.py").read_text(encoding="utf-8")
    try:
        destination = validate(proposal, workspace, MODULE_NAME, source)
    except ProposalRejected as error:
        return [f"rejected: {error}"], current

    before_files = snapshot(workspace)
    accepted = False
    try:
        destination.write_text(proposal.content, encoding="utf-8")
        after = measure(workspace, MODULE_NAME)
        failures = regressions(baseline, after)
        files = snapshot(workspace)
        files.pop(proposal.path, None)
        if files != before_files:
            failures.append("fixture files changed during the test run")
        accepted = not failures
    finally:
        if not accepted:
            destination.unlink(missing_ok=True)
    return failures, after if accepted else current
