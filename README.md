# Coverage Agent

A LangGraph loop that measures line and branch coverage on the bundled toy module (`fixtures/toy_pricing`), proposes pytest tests, and keeps a candidate only if all tests pass, no previously covered line or branch is lost, and coverage rises.

Live exhibit: [https://coverage.aniketshinde.dev](https://coverage.aniketshinde.dev)

![Recorded coverage verifier exhibit](coverage-demo/transfer-quality-desktop.png)

## Architecture

Each run copies `fixtures/toy_pricing` into a temporary directory and executes a `StateGraph` (`graph/graph.py`) with a maximum of 3 attempts:

```mermaid
flowchart LR
    A[auditor<br/>pytest --cov baseline] -->|missing lines or branches| W[writer<br/>proposal plugin]
    A -->|fully covered or baseline failed| E([END])
    W --> V[verifier<br/>validate + pytest --cov + regressions]
    V -->|running: retry <= 3| W
    V -->|improved or stopped| E
```

- **Auditor** (`graph/nodes.py`): runs `pytest --cov` on the baseline fixture and records executed lines, branches, and test outcomes.
- **Writer** (`graph/writers.py`, `graph/cases.py`): `ScriptedWriter` (offline default), `CaseWriter` (offline data-only JSON rendered by trusted code), or opt-in `ClaudeWriter`.
- **Verifier** (`graph/nodes.py`, `graph/validation.py`, `graph/measure.py`): checks path and AST allowlist rules before running pytest, confirms all baseline tests still pass, checks no previously covered line or branch was lost, and requires line or branch coverage to increase. Rejected candidates are deleted from the temporary workspace.

## Runnable commands

Run from the repository root. Default commands are offline and make no paid API calls.

```text
python scripts/check.py                                 # run offline demo and pytest via uv
py -3.13 main.py                                        # offline scripted demo (1 discarded, 1 accepted)
py -3.13 main.py --cases proposals/agent_cases.json     # offline data-only JSON case proposal
py -3.13 -m pytest                                      # contract tests
python -m transfer.quality                              # fixed five-fault diagnostic replay
python -m transfer.experiment baseline                  # transfer experiment direct baseline
python -m transfer.experiment positive                  # transfer experiment four-case proposal
python -m transfer.experiment wrong                     # deliberately wrong expectation (exits 1)
python -m transfer.full_suite                           # compare original 64-test suite before/after
```

`py -3.13 main.py --writer claude --allow-paid-api` enables the SDK writer (up to 3 calls, `$0.50` budget each). That path is tested only against a fake `query()` and has not been run against the live API.

## Recorded evidence

All evidence below is offline, authored, and nonblind (cases and targets were written with the source visible).

### Toy module JSON cases (`proposals/README.md`)

On `fixtures/toy_pricing/toy_pricing.py` (baseline: `7/17` lines, `3/12` branches):

| File | Result | Lines after | Branches after |
| --- | --- | ---: | ---: |
| `proposals/agent_cases.json` | accepted, exit 0 | 17/17 | 12/12 |
| `proposals/negative_wrong_expectation.json` | discarded (`assert 5 == 9`), exit 1 | 7/17 | 3/12 |
| `proposals/negative_extra_field.json` | rejected before execution, exit 2 | not run | not run |

### Transfer experiment (`transfer/REPORT.md`)

On the pure `graph.measure.regressions` function using synthetic measurement records (coverage counts cover all of `graph/measure.py`):

| Run | Passing tests | Lines | Branches |
| --- | ---: | ---: | ---: |
| Direct baseline | 1 | 23/59 | 4/18 |
| Direct baseline + `transfer/positive.json` | 5 | 26/59 | 8/18 |
| Original project suite | 64 | 54/59 | 14/18 |
| Original suite + `transfer/positive.json` | 68 | 56/59 | 16/18 |

### Bounded five-fault diagnostic (`docs/TEST-QUALITY-EVIDENCE.md`)

To check whether passing coverage gains notice behavioral bugs, `python -m transfer.quality` replays five fixed, same-author mutants of `graph.measure.regressions` against each group separately:

| Group | Lines (baseline + group) | Branches (baseline + group) | Authored mutants detected (group alone) |
| --- | ---: | ---: | ---: |
| Baseline (1 direct test) | 23/59 | 4/18 | 0/5 |
| One-test proposal (`line_gain` only, accepted) | 23/59 | 5/18 | 2/5 |
| Four-test proposal (`transfer/positive.json`, accepted) | 26/59 | 8/18 | 4/5 |

All three groups missed the baseline-test regression mutant (ignoring missing or failing baseline tests). This diagnostic covers one function and five same-author, implementation-aware mutants; it is not a generalized fault-detection estimate and is not used as a production acceptance gate.

## Repository layout

- `main.py` — CLI entry point for the offline toy-module loop and opt-in SDK writer.
- `graph/` — LangGraph state, nodes, measurement, validation, JSON case renderer, and writers.
- `fixtures/toy_pricing/` — bundled 17-statement toy module and baseline test.
- `proposals/` — offline JSON case proposals and recorded run notes (`proposals/README.md`).
- `transfer/` — transfer experiment and fixed five-fault diagnostic replay (`transfer/REPORT.md`).
- `docs/TEST-QUALITY-EVIDENCE.md` — full five-fault diagnostic method, results, and limits.
- `coverage-demo/` — static exhibit builders, recorded evidence JSON, and captures.
- `scripts/check.py` — basic check runner (`main.py` and `pytest` via `uv`).
- `PROJECT.md` — current project run/check notes and decisions.

## Limits

- `main.py` accepts no repository path argument; only the bundled `fixtures/toy_pricing` module runs.
- Schema validation and the AST allowlist narrow inputs; they are not an OS sandbox.
- `ClaudeWriter` is tested only with a fake `query()`, not against the live API.
- Line and branch coverage record executed code, not correctness of expected values.
