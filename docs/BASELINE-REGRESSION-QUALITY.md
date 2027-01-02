# Follow-up diagnostic: `tests/test_baseline_regression.py` vs. current `graph/measure.py`

This document records a separate, canonical follow-up diagnostic against the **current** `graph.measure.regressions` implementation (after the `sorted(before["tests"])` fix in `59fe81a`). It is strictly separate from the archived frozen `0/5, 2/5, 4/5` experiment in [`docs/TEST-QUALITY-EVIDENCE.md`](TEST-QUALITY-EVIDENCE.md), which remains unchanged and continues to run against [`transfer/frozen/measure.py`](../transfer/frozen/measure.py).

No model call, paid inference, external dataset, or production acceptance rule change is involved. The five fixed mutants are the same same-author, implementation-aware replacements defined in `transfer.quality.MUTANTS`. This result is not a generalized mutation score or fault-detection estimate.

## Reproduce

From the repository root (offline, using existing dependencies):

```text
python -m transfer.baseline_quality
python -m pytest -q tests/test_baseline_quality.py
python -m pytest -q tests/test_baseline_regression.py
```

The historical frozen experiment remains separately reproducible via `python -m transfer.quality`.

## Inputs and hashes (LF-normalized SHA-256)

| Role | Path | LF SHA-256 |
| --- | --- | --- |
| Current source under test | `graph/measure.py` | `831569b93407efa051d7db985e41737e830b1d53d7bf661f44a2655044d548b2` |
| Archived frozen source (historical only) | `transfer/frozen/measure.py` | `b2d659f97e64700022a536ccf3b46090e8900b0a111bf3f61d68f6db5673f6e1` |
| Focused test suite (9 collected tests) | `tests/test_baseline_regression.py` | `4242fd54945ea6dd09134c2bf99e99ce485521a3e0bcb0fbcd4bdcfdab85d8cb` |

Measured locally with Python `3.13.5` and `pytest 9.2.0` (`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, `--noconftest`, `-p no:cacheprovider`, restricted `ENV_KEYS`, disposable temp workspace per variant).

## Classification rule

`transfer.baseline_quality` reuses `transfer.quality.classify` directly:
- `detected`: complete expected collection (all 9 tests), exit code `1`, at least one `AssertionError` failure, zero errors/skips.
- `survived`: complete expected collection, exit code `0`, all 9 tests passed.
- `invalid`: timeouts, missing/malformed reports, unexpected collection, errors/skips, non-assertion failures, or unexpected exit codes. Invalid runs fail the diagnostic rather than counting as detections.

## Measured results

Summary: `5/5` detected, `0` survived, `0` invalid (`original` survived with 9/9 passed).

| Variant | Status | Exit | Assertion failures (of 9) |
| --- | --- | ---: | ---: |
| `original` (unmodified `graph/measure.py`) | Survived | 0 | 0 |
| `ignore_candidate_failure` | Detected | 1 | 1 |
| `ignore_baseline_test_regression` | Detected | 1 | 7 |
| `reverse_lost_lines` | Detected | 1 | 7 |
| `reverse_lost_branches` | Detected | 1 | 1 |
| `require_both_gains` | Detected | 1 | 7 |

```mermaid
xychart-beta
    title "Assertion failures per mutant (tests/test_baseline_regression.py, 9 tests)"
    x-axis ["ignore_cand", "ignore_base", "rev_lines", "rev_branches", "both_gains"]
    y-axis "Assertion failures" 0 --> 9
    bar [1, 7, 7, 1, 7]
```

## Limits and non-claims

- Same-author, implementation-aware, fixed 5-mutant set on one pure comparison function (`graph.measure.regressions`).
- `5/5` here means only that `tests/test_baseline_regression.py` detected each of these five specific replacements via `AssertionError` with zero invalid runs.
- Not directly comparable to the historical `0/5, 2/5, 4/5` scores, which tested the archived frozen `measure.py` against the direct baseline and JSON-rendered transfer proposals under `transfer.quality`.
- Not used as a production quality gate or acceptance rule.
