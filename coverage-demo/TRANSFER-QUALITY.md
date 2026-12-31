# Transfer page: fault-detection section

Staged for approval. Not deployed; the earlier Vercel deployment is unchanged.

Browser file: `coverage-demo/transfer-web/index.html` (the only file to upload).

Run B gains "Coverage is not fault detection", parsed by `coverage-demo/build_transfer.py` from `git show 6530f71:docs/TEST-QUALITY-EVIDENCE.md`. The build needs that commit in the local repository. The replay (`c423ad4`) was not run here.

| Group | Lines | Branches | Authored mutants detected |
| --- | --- | --- | --- |
| Baseline | 23/59 | 4/18 | 0/5 |
| One-case proposal | 23/59 | 5/18 | 2/5 |
| Four-test proposal | 26/59 | 8/18 | 4/5 |

Coverage is for the direct test plus each proposal; mutant counts are each group alone. All three miss the baseline-test regression. Scope: one function, five faults, same author, nonblind; not a defect-detection estimate or a gate.

Checked with headless Chrome over a temporary local server: `/` and `/index.html` return the file bytes, an unknown path returns 404, both runs switch at 1280px and emulated 390px without page overflow, no page exceptions or off-site requests. The in-page link was clicked, but its scroll position was not confirmed. Capture: `transfer-quality-desktop.png`.
