# Transfer experiment: coverage regression comparison

The target is the existing pure `graph.measure.regressions` function, not the toy fixture. It compares two synthetic coverage/test records and returns reasons for rejecting a candidate. The trusted measurement runner copies the exact source into a temporary workspace, executes only the fixed baseline and tests rendered from bounded JSON, and uses the existing `graph.measure.measure`, `regressions`, and AST validation machinery. The target function does not access the filesystem or run a subprocess. Pytest itself is launched by the trusted measurement harness.

## Frozen inputs and proposal sequence

Before authoring the cases, the public contract in `CONTRACT.md` and the direct baseline in `baseline/tests/test_existing.py` were written and measured. The runner checks LF-normalized SHA-256 hashes of those two files and `graph/measure.py` against values in `experiment.py`, rejecting changes to frozen inputs. The direct baseline covers an unchanged measurement and expects the no-improvement reason.

The agent in this session authored `positive.json` offline using that contract: cases for line gain, branch gain, and a failed candidate. After a full-suite coverage run, the normal coverage report showed that the existing suite already exercised those cases, so the agent added a case for loss of previously covered lines and branches. Source had been read to select the target and determine the exact diagnostic strings; this is not a blinded or independent evaluation. The agent did not inspect uncovered targets beyond normal coverage output. `wrong.json` deliberately supplies an incorrect expected reason. All records are synthetic and public; no private inputs or live/paid inference were used.

## Results

Measurements below are from the existing local Python 3.10 environment with pytest and pytest-cov. Counts cover **all of `graph/measure.py`**, including measurement code outside the pure target; they are not per-function coverage percentages.

| Run | Passing tests | Lines | Branches |
| --- | ---: | ---: | ---: |
| Direct baseline | 1 | 23 / 59 | 4 / 18 |
| Direct baseline plus four cases | 5 | 26 / 59 | 8 / 18 |
| Original project suite | 64 | 54 / 59 | 14 / 18 |
| Original suite plus four cases | 68 | 56 / 59 | 16 / 18 |

The original-suite comparison runs the two test files present before this experiment, `tests/test_cases.py` and `tests/test_workflow.py`. All 64 individual baseline test IDs remained passing. The combined run uses the same validated, fixed rendering with its import redirected to the actual `graph.measure` module. The direct run uses a temporary copy of the source and baseline. The original tests, toy fixture, and exhibit were not changed.

The wrong-expectation run retained its one direct baseline test, failed the generated assertion, and was rejected even though it executed an additional branch. The verifier requires passing tests, retention of prior test IDs and coverage, and an increase in line **or** branch coverage. The fixed adapter restricts size, case count, keys, types, names, and numeric ranges; it renders only literals into fixed assertions and runs the existing AST allowlist before pytest. A test also checks that code-like input remains literal data. These checks reduce the proposal surface; they are not an operating-system sandbox.

## Reproduce

With the project's dependencies installed, from the repository root:

```text
python -m transfer.experiment baseline
python -m transfer.experiment positive
python -m transfer.experiment wrong
python -m transfer.full_suite
python -m pytest -q
```

The `wrong` command exits 1 intentionally. `full_suite` compares the two original test files before and after the recorded positive cases; it does not include the newly added adapter tests in its 64-test baseline. `pytest -q` also checks the adapter and its rejection boundary.

## Limits and next steps

This is one manually authored set of cases for one pure function with synthetic inputs, using a purpose-built schema and trusted renderer. It does not demonstrate a live generation loop, autonomous discovery, generalized AI accuracy, arbitrary repository support, or correctness of a test oracle. Coverage growth alone cannot prove semantic correctness: the loss-message assertions reflect the implementation observed during this experiment, and a wrong but implementation-consistent expectation can still pass. The extra direct baseline is not the complete existing suite; the separate full-suite measurement addresses retention and the observed gain against those existing tests.

A practical tool would need explicit, reviewed contracts and oracle provenance, schemas and adapters for additional function signatures, stronger isolation for untrusted targets and test processes, reproducible dependency environments, robust handling of nondeterminism and flaky tests, and evaluation across genuinely independent modules and held-out cases. Any live model integration would also need explicit cost and data controls. The current fixed target and fixed test lists deliberately do not accept arbitrary repositories, paths, imports, commands, or executable proposals.
