"""Build a separate staged candidate exhibit under coverage-demo/candidate/.

Reuses coverage-demo/build_transfer.py verbatim without modifying the live exhibit
at coverage-demo/transfer-web/index.html. Adds a clearly separated follow-up section
for the canonical current-source diagnostic in docs/BASELINE-REGRESSION-QUALITY.md.
"""
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT_DIR = HERE / "candidate"

MUTANT_LABELS = {
    "ignore_candidate_failure": "Ignore candidate failure",
    "ignore_baseline_test_regression": "Ignore missing or failing baseline tests",
    "reverse_lost_lines": "Reverse lost-lines subtraction",
    "reverse_lost_branches": "Reverse lost-branches subtraction",
    "require_both_gains": "Require both line and branch gain",
}


def _load_build_transfer():
    spec = importlib.util.spec_from_file_location("build_transfer", HERE / "build_transfer.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def parse_followup_doc(text: str) -> dict:
    """Parse hashes, runtime, and exact per-mutant table from docs/BASELINE-REGRESSION-QUALITY.md."""
    hashes = dict(re.findall(r"^\| [^|]+ \| `([^`]+)` \| `([0-9a-f]{64})` \|$", text, re.M))
    required_paths = {
        "graph/measure.py",
        "transfer/frozen/measure.py",
        "tests/test_baseline_regression.py",
    }
    if not required_paths.issubset(hashes):
        raise ValueError(f"missing expected hash rows: {required_paths - set(hashes)}")

    total_match = re.search(r"Focused test suite \((\d+) collected tests\)", text)
    if not total_match:
        raise ValueError("missing collected test count")
    total_tests = int(total_match.group(1))

    runtime_match = re.search(r"Python `([^`]+)` and `pytest ([^`]+)`", text)
    if not runtime_match:
        raise ValueError("missing runtime versions")

    summary_match = re.search(
        r"Summary: `(\d+)/(\d+)` detected, `(\d+)` survived, `(\d+)` invalid",
        text,
    )
    if not summary_match:
        raise ValueError("missing summary line")
    detected, total_mutants, survived, invalid = map(int, summary_match.groups())

    rows = re.findall(
        r"^\| `([a-z_]+)`(?: \([^)]*\))? \| (Survived|Detected) \| (\d+) \| (\d+) \|$",
        text,
        re.M,
    )
    if len(rows) != 6:
        raise ValueError(f"expected 6 variant rows (original + 5 mutants), got {len(rows)}")

    variants = []
    for name, status, exit_code, assertion_failures in rows:
        variants.append({
            "name": name,
            "label": "Unmodified graph/measure.py" if name == "original" else MUTANT_LABELS[name],
            "status": status,
            "exit_code": int(exit_code),
            "assertion_failures": int(assertion_failures),
        })

    mutants = [v for v in variants if v["name"] != "original"]
    if (
        len(mutants) != total_mutants
        or sum(v["status"] == "Detected" for v in mutants) != detected
        or sum(v["status"] == "Survived" for v in mutants) != survived
        or invalid != 0
    ):
        raise ValueError("follow-up summary does not match variant rows")

    return {
        "hashes": {k: hashes[k] for k in sorted(required_paths)},
        "total_tests": total_tests,
        "python": runtime_match.group(1),
        "pytest": runtime_match.group(2),
        "summary": {
            "detected": detected,
            "survived": survived,
            "invalid": invalid,
            "total_mutants": total_mutants,
            "score": f"{detected}/{total_mutants}",
        },
        "variants": variants,
    }


def verify_inputs(data: dict) -> None:
    """Confirm recorded hashes in docs/BASELINE-REGRESSION-QUALITY.md match current files."""
    for rel_path, expected in data["hashes"].items():
        actual = lf_sha256(ROOT / rel_path)
        if actual != expected:
            raise RuntimeError(f"hash mismatch for {rel_path}: expected {expected}, got {actual}")


def followup_section(bt, data: dict) -> str:
    """Render the clearly separated current-source follow-up section using existing styles."""
    esc = bt.esc
    summary = data["summary"]
    total = data["total_tests"]
    mutants = [v for v in data["variants"] if v["name"] != "original"]
    dots = "".join(f'<i class="{"on" if v["status"] == "Detected" else ""}"></i>' for v in mutants)

    def meter(count: int) -> str:
        pct = 100.0 * count / total
        return (
            f'<p class="meter"><b>{count}/{total}</b>'
            f'<span aria-hidden="true"><i style="width:{pct:.2f}%"></i></span></p>'
        )

    rows = []
    for v in data["variants"]:
        cls = "hit" if v["status"] == "Detected" else "soft"
        if v["name"] == "original":
            status_html = f'<span class="soft">{esc(v["status"])} (control)</span>'
        else:
            status_html = f'<span class="{cls}">{esc(v["status"])}</span>'
        rows.append([
            esc(v["label"]) + f' <span class="soft">(<code>{esc(v["name"])}</code>)</span>',
            status_html,
            f"<code>{v['exit_code']}</code>",
            meter(v["assertion_failures"]),
        ])

    provenance = "\n".join([
        "Command: python -m transfer.baseline_quality",
        f"Current graph/measure.py LF SHA-256:          {data['hashes']['graph/measure.py']}",
        f"Frozen transfer/frozen/measure.py LF SHA-256: {data['hashes']['transfer/frozen/measure.py']}",
        f"tests/test_baseline_regression.py LF SHA-256: {data['hashes']['tests/test_baseline_regression.py']}",
        f"Runtime: Python {data['python']}, pytest {data['pytest']}",
    ])

    summary_card = (
        '<div class="followup-grid">'
        '<div class="card">'
        '<h3>Standalone regression suite</h3>'
        f'<p class="soft"><code>tests/test_baseline_regression.py</code> ({total} tests), run alone</p>'
        '<p class="label">Authored faults caught</p>'
        f'<p class="score">{summary["score"]}</p>'
        f'<p class="dots" aria-hidden="true">{dots}</p>'
        f'<p class="soft">Invalid runs: {summary["invalid"]} · Unmodified control: passed ({total}/{total})</p>'
        '</div>'
        '<div class="card">'
        '<h3>Why this is separate</h3>'
        '<p>The archived <strong>0/5 → 2/5 → 4/5</strong> experiment above ran JSON-rendered proposals '
        'against the frozen pre-fix snapshot (<code>transfer/frozen/measure.py</code>).</p>'
        '<p>This follow-up runs a dedicated pytest file against current <code>graph/measure.py</code> '
        'after the <code>sorted(before["tests"])</code> contract fix (commit <code>59fe81a</code>). '
        'Their counts are not directly comparable.</p>'
        '</div>'
        '</div>'
    )

    return (
        '<div id="baseline-followup">'
        '<h2>Separate follow-up: current-source five-fault diagnostic</h2>'
        '<p class="soft">Recorded separately in <code>docs/BASELINE-REGRESSION-QUALITY.md</code>; '
        'does not overwrite or alter the archived 0/5 → 2/5 → 4/5 experiment above.</p>'
        + summary_card
        + bt.table(
            ["Variant", "Status", "Exit", f"Assertion failures (of {total})"],
            rows,
        )
        + bt.details("Verified source hashes and reproduction command", provenance)
        + '<p class="soft"><strong>Scope:</strong> same-author, five fixed implementation-aware mutants '
        'from <code>transfer.quality.MUTANTS</code> on one pure function (<code>graph.measure.regressions</code>). '
        'Reuses <code>transfer.quality.classify</code>: detection requires complete collection, ≥1 '
        '<code>AssertionError</code>, zero errors/skips, and exit 1. Not a generalized mutation score '
        'and not a production acceptance gate.</p>'
        '</div>'
    )


EXTRA_STYLE = (
    ".followup-grid{display:grid;grid-template-columns:1fr 1.4fr;gap:12px;margin:12px 0}"
    ".followup-grid .card p{max-width:none}"
    "#baseline-followup .meter{margin:0;min-width:120px}"
    "@media(max-width:760px){.followup-grid{grid-template-columns:minmax(0,1fr)}}"
)


def build_candidate(out_dir: Path = OUT_DIR) -> dict:
    bt = _load_build_transfer()
    doc_path = ROOT / "docs" / "BASELINE-REGRESSION-QUALITY.md"
    data = parse_followup_doc(doc_path.read_text(encoding="utf-8"))
    verify_inputs(data)

    transfer_html = bt.transfer_run()
    anchor = '<h2>The target function</h2>'
    if transfer_html.count(anchor) != 1:
        raise RuntimeError("expected target function anchor once in transfer_run()")
    transfer_html = transfer_html.replace(anchor, followup_section(bt, data) + anchor, 1)

    page = bt.PAGE.replace("</style>", EXTRA_STYLE + "\n</style>", 1)
    page = page.replace(
        "<title>Coverage verifier: recorded replay of two runs</title>",
        "<title>Coverage verifier: staged candidate exhibit</title>",
        1,
    )
    page = page.replace("@RUNS@", bt.toy_run() + transfer_html, 1)

    out_dir.mkdir(parents=True, exist_ok=True)
    index_path = out_dir / "index.html"
    index_path.write_text(page, encoding="utf-8", newline="\n")

    manifest = {
        "schema_version": 1,
        "kind": "staged-candidate-exhibit",
        "live_path_modified": False,
        "live_path": "coverage-demo/transfer-web/index.html",
        "candidate_path": "coverage-demo/candidate/index.html",
        "candidate_lf_sha256": lf_sha256(index_path),
        "input_lf_sha256": {
            "coverage-demo/build_transfer.py": lf_sha256(HERE / "build_transfer.py"),
            "docs/BASELINE-REGRESSION-QUALITY.md": lf_sha256(doc_path),
            **data["hashes"],
        },
        "historical_experiment": {
            "source_commit": "6530f71",
            "scores": [0, 2, 4],
            "total_mutants": 5,
            "frozen_archive_lf_sha256": data["hashes"]["transfer/frozen/measure.py"],
        },
        "followup_diagnostic": {
            "source_path": "graph/measure.py",
            "test_path": "tests/test_baseline_regression.py",
            "total_tests": data["total_tests"],
            "python": data["python"],
            "pytest": data["pytest"],
            "summary": data["summary"],
            "variants": data["variants"],
        },
        "scope": (
            "Same-author diagnostic, five fixed mutants on graph.measure.regressions. "
            "Separate from the archived frozen 0/5, 2/5, 4/5 experiment. "
            "Not a generalized mutation score or production acceptance gate."
        ),
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return manifest


def main() -> None:
    manifest = build_candidate()
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
