# Transfer page, revised layout

Private local candidate. Not deployed or published.

## Standalone page

`coverage-demo/transfer-web/index.html` opens directly from disk. One file, system font names, no server, network requests or live execution. The `transfer-web` folder can be copied on its own.

It opens on Run B; buttons switch to Run A. Without JavaScript both runs are listed.

`coverage-demo/build_transfer.py` generates the page from committed records and runs no tests or coverage. It was rewritten for this layout.

```text
python coverage-demo/build_transfer.py
```

## Layout

For each run: target, before and after line/branch counts, run flow (baseline, proposed cases, test and verify, accept or reject), accepted and rejected examples. Run A adds the line-by-line listing; Run B adds the target function. Architecture and methodology follow. The recorded-replay and nonblind notice is at the top.

## Numbers, as recorded

| Run | Comparison | Lines | Branches | Source |
| --- | --- | --- | --- | --- |
| A, toy fixture | accepted cases | 7/17 to 17/17 | 3/12 to 12/12 | `coverage-demo/evidence.json` (`cc8e2af`) |
| B, `graph/measure.py` | original suite, 64 to 68 tests | 54/59 to 56/59 | 14/18 to 16/18 | `transfer/REPORT.md` (`6fde44f`) |
| B, `graph/measure.py` | direct baseline, 1 to 5 tests | 23/59 to 26/59 | 4/18 to 8/18 | `transfer/REPORT.md` (`6fde44f`) |

Run B cases and target come from `ac8f677`. The runs have different scopes; their numbers are not comparable or additive. No line or branch counts were recorded for Run B's rejected case, and no per-line results for Run B.

## Limits

- Offline cases written by a coding agent under human direction, after reading the source. Not blinded. `lost_coverage` was added after seeing the full-suite report; the existing suite already exercised the other three cases.
- No paid or live model. No claim about generic coverage quality or other repositories.
- Run B's report gives Python 3.10, while project instructions say 3.11+. The report commit precedes the code commit.

## Checks

Headless Chrome, 1280x900 and emulated 390x844: both runs selected by mouse with all disclosures open, Enter-key switch to Run A, no page-level horizontal overflow, no console errors, no non-file requests. Not tested: physical device, other browser engines, screen reader, JavaScript disabled. pytest and coverage experiments were not rerun.

Captures (full page, Run B, disclosures closed): `transfer-polished-desktop.png`, `transfer-polished-mobile.png`. The earlier `transfer-desktop.png`, `transfer-mobile.png` and `TRANSFER-DEMO.md` describe the previous layout and are kept unchanged.

## Rights

Repository code, synthetic records and text and styling written for this page. No taiga-back code, private inputs, third-party assets or embedded fonts; the PNGs contain glyphs from locally installed fonts. AI-assisted under the owner's direction. The repository has no license file; confirm clearance before publication.
