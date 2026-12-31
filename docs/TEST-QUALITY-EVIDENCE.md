# Test-quality evidence: fixed behavioral mutants

This is a local, data-only extension of the verifier transfer experiment in `transfer/REPORT.md` (6fde44f/ac8f677). It examines only the pure `graph.measure.regressions` comparison function, using synthetic measurement records. The cases and mutants were authored with knowledge of the implementation and each other by the same agent author; this is explicitly nonblind, not independent evaluation. No model call, paid inference, new dependency, external dataset, or leaderboard is involved. These results do not support a generalization claim.

## Method

`python -m transfer.quality` first uses the existing verifier on the original frozen target to check acceptance of two bounded JSON proposals: the recorded four-case `transfer/positive.json`, and a deliberately weak proposal containing only its `line_gain` case. The latter is selected from the recorded file, not generated code. It then runs the direct baseline and each proposal **separately**, on the original and five fixed source mutants, in fresh temporary fixtures. The baseline and target are copied using the original frozen-input checks; the recorded positive input also has a normalized-LF SHA-256 check. Proposals use the existing data-only parser, renderer, and AST validation. The test process runs a fixed pytest command with plugin autoload disabled and a restricted environment; this is not an OS sandbox.

Each mutant is a single fixed replacement, required to match exactly once. `tests/test_quality.py` supplies a valid behavioral witness showing each mutant changes the original result. A detection requires a complete expected test collection, at least one assertion failure, no errors or skips, and the expected pytest exit code. Timeouts, collection failures, other errors, missing reports, and unexpected exits are invalid, not detections; the experiment fails rather than counting them. The original must pass and both proposals must be accepted before results are reported. A survivor means only that this specific test group did not detect that specific mutant.

## Measured results

Measured locally with Python 3.13.7, pytest 8.4.2, pytest-cov 7.1.0 and coverage.py 7.14.1. Counts cover all of `measure.py`, not just `regressions`. Existing direct baseline: 1 passing test, 23/59 lines and 4/18 branches. With the recorded proposal: 5 passing tests, 26/59 lines and 8/18 branches, accepted. With the weak proposal: 2 passing tests, 23/59 lines and 5/18 branches, accepted. The gate allows improvement in either lines or branches and requires baseline test retention and no lost coverage.

| Authored behavioral mutant | Direct baseline | Recorded proposal alone | Weak proposal alone |
| --- | --- | --- | --- |
| Ignore candidate failure | Survived | Detected | Survived |
| Ignore missing or failing baseline tests | Survived | Survived | Survived |
| Reverse lost-lines subtraction | Survived | Detected | Detected |
| Reverse lost-branches subtraction | Survived | Detected | Survived |
| Require both line and branch gain | Survived | Detected | Detected |

All three groups passed the unmodified target. Across this deliberately selected set the baseline detected 0/5, the recorded proposal 4/5, and the weak proposal 2/5. Baseline and proposal were measured separately; the union of their detections is the same as the proposal alone because the baseline detected none. A combined mutant run was not measured. The survivor involving prior test outcomes exposes a gap even in the recorded proposal. Reversing the loss calculations also reports newly covered items as losses, so these are behavioral faults on the supplied inputs, not merely cosmetic changes.

The positive proposal's normalized-LF SHA-256 is `edb82f4d32b1ceb029276fd31908d0e422a90ec254d7f304ad2e71966013e575`. The existing transfer report retains its separate comparison against the original 64-test project suite; the mutant matrix above does not replay that full suite and should not be interpreted as its mutation score.

## Reproduce

From the repository root in an environment with the existing project dependencies:

```text
python -m transfer.quality
python -m pytest -q tests/test_quality.py
python -m pytest -q
```

The quality command prints acceptance measurements and per-test outcomes for every fixture. It uses no paths or commands supplied by a proposal. Exact interpreter and dependency versions may affect coverage accounting; frozen hashes are normalized for CRLF/LF differences.

## Decision and limits

A mandatory or optional production quality gate is not justified by this experiment. Five same-author, implementation-aware mutants for one function are too narrow to calibrate a meaningful threshold; encoding them as a gate would favor tests tailored to these known mutations and could reject useful tests that target different behavior. The replay is an optional, fixed diagnostic, not a new acceptance rule. In particular, the weak proposal demonstrates that a passing coverage increase is insufficient evidence of behavioral strength, but its score does not estimate real defect detection. A broader gate would require independently designed, reviewed fault models and contracts across multiple targets, plus separate evaluation of false positives and execution isolation.
