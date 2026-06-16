# Coverage Agent

## What this is
A LangGraph orchestration harness that drives the Claude Agent SDK 
to improve test coverage on real Python codebases.

Target repo: taigaio/taiga-back (Django REST API, ~82% coverage)

## Architecture
- Auditor node: runs pytest --cov, parses XML report, identifies 
  modules below a coverage threshold
- Writer node: calls Claude Agent SDK (query()) with a scoped 
  prompt per module to generate pytest tests
- Verifier node: re-runs pytest --cov, checks coverage delta is 
  positive and no existing tests regressed
- Router: conditional edge — pass moves to next module or END, 
  regression routes back to Writer with failures attached

## Rules
- Never modify existing tests, only add new ones
- One module per Writer invocation, keep prompts scoped
- Set max_budget_usd=0.50 on every query() call
- Verifier must confirm both: coverage increased AND all 
  prior tests still pass
- Max 3 retry loops per module before moving on

## Stack
- LangGraph 1.0 (StateGraph, conditional edges)
- Claude Agent SDK (query(), AsyncIterator)
- pytest-cov for measurement
- Python 3.11+

## Git Rules
- No Meta-Commentary: Never use words like "portfolio," "recruiter," "sleek," "professional," or "hireable."
- Technical Objectivity: Describe what changed in the code logic, not why it helps my career. (e.g., Use "feat: add affine transform," NOT "optimized for sleekness").
- No "Finals": Never use the words "final," "overhaul," or "classic."
- Atomic Staging: NEVER use git add .. You must stage files selectively.
- If you change code, commit it as feat: or fix:.
- If you change documentation, commit it separately as docs:.
- If you change assets or licenses, commit them as chore:.
- The Mirror Test: If a commit message looks like a marketing pitch, rewrite it to sound like a compiler log.
