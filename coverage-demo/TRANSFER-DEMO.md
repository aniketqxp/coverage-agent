# Transfer demo: two recorded runs

Private local candidate. Not deployed or published.

## Open

Open `coverage-demo/transfer-web/index.html` in a browser. It is one self-contained file: no server, network requests or live execution. Choose a run, then Baseline, Accepted or Rejected. It needs JavaScript to switch views; without it, all six cases are listed.

Regenerate the page from committed records (runs no tests or coverage):

```text
python coverage-demo/build_transfer.py
```

## Evidence sources

| Shown | Source | Commits |
| --- | --- | --- |
| Run A, toy fixture | `coverage-demo/evidence.json` | `cc8e2af` (exhibit); `a749fbe` holds its earlier capture, on a separate branch |
| Run B, counts and narrative | `transfer/REPORT.md` | `6fde44f` |
| Run B, cases and target | `transfer/*.json`, `transfer/baseline/`, `graph/measure.py` | `ac8f677` |

## Run B results, as recorded

Counts cover all of `graph/measure.py`.

| Comparison | Passing tests | Lines | Branches |
| --- | --- | --- | --- |
| Direct baseline, then four cases | 1 to 5 | 23/59 to 26/59 | 4/18 to 8/18 |
| Original suite, then four cases | 64 to 68 | 54/59 to 56/59 | 14/18 to 16/18 |

The deliberately wrong case was rejected. The report records no counts for it.

## Limits

- Cases are offline, authored by a coding agent under human direction, and not blinded. `lost_coverage` was added after seeing the full-suite report.
- One toy module and one pure function. No claim about generic coverage quality, other repositories or AI accuracy. No paid or live model.
- Coverage does not establish that an expected value is correct. Schema and AST checks are not a sandbox.
- The report gives Run B's environment as Python 3.10; the project instructions say 3.11+. Run B was not re-measured here.
- The report commit (`6fde44f`) precedes the code commit (`ac8f677`), so history alone does not show the code that produced the numbers is the committed code. The three frozen-input hashes in `transfer/experiment.py` match the current files.

## Verification of this page

Headless Chrome at 1280x900 and 390x844 (emulated, not a physical device): all six run/case states selected by mouse events, Enter-key activation on the Baseline button, no page-level horizontal overflow, no console errors, no non-file requests. No screen-reader test and no other browser engine. Coverage experiments and pytest were not rerun.

Captures show Run B, Accepted: `transfer-desktop.png`, `transfer-mobile.png`.

## Rights

- The page contains only this repository's code, synthetic records and text written for it. No taiga-back code, private inputs, third-party images, scripts or web fonts.
- Fonts are referenced by system name (Georgia, Consolas, Menlo, generic fallbacks); none are embedded. The PNGs contain glyphs rendered from locally installed fonts.
- Code, cases and text were produced with AI agent assistance under the owner's direction.
- The repository has no license file, so no reuse license is granted. The owner should confirm clearance before any publication.
