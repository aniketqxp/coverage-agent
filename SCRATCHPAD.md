## Done
- Repo created
- Scaffolding graph skeleton
- Implement Auditor node (real pytest --cov subprocess call)
- Implement Writer stub (prints scoped Claude Agent SDK prompt)
- Implement Verifier stub (real pytest --cov rerun and coverage delta check)

- Auditor, writer, verifier loop runs end to end on `fixtures/toy_pricing`
  in a temporary copy (line and branch coverage, max 3 attempts)
- Pluggable writer: `ScriptedWriter` (offline) and `ClaudeWriter` (SDK)
- Proposal path and AST allowlist checks before execution
- `CaseWriter`: data-only JSON cases rendered by trusted code (`proposals/README.md`)
- No repository path argument; only the bundled toy module can run

## Run (Python with pytest, pytest-cov, langgraph, claude-agent-sdk; checked on 3.13)
- `py -3.13 main.py`: offline scripted demo
- `py -3.13 -m pytest`: contract tests
- `py -3.13 main.py --cases proposals/agent_cases.json`: offline JSON cases
- `py -3.13 main.py --writer claude --allow-paid-api`: paid API, up to 3 calls at $0.50 budget each

## Limits
- `ClaudeWriter` is tested only against a fake `query()`; never run against the API
- The AST allowlist is not an OS sandbox
- Only the toy module is supported; the taiga-back run path was removed
  (previous version: commit 622316b)

## Next
- Run `ClaudeWriter` once on the toy module and record the result
- Isolate test execution before pointing the loop at a real repository
