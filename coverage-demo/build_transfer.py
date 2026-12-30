"""Write transfer-web/index.html from committed records. Runs no tests and no coverage."""

import ast
import html
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def read(path):
    return (ROOT / path).read_text(encoding="utf-8-sig")


def esc(value):
    return html.escape(str(value), quote=False)


def pre(text):
    return f'<pre tabindex="0">{esc(text.strip())}</pre>'


def report_rows():
    """Parse the results table of transfer/REPORT.md: {run: (tests, lines, branches)}."""
    rows = re.findall(r"^\| ([^|]+?) \| (\d+) \| (\d+) / (\d+) \| (\d+) / (\d+) \|$",
                      read("transfer/REPORT.md"), re.M)
    assert len(rows) == 4, "report table changed"
    return {r[0]: (int(r[1]), (int(r[2]), int(r[3])), (int(r[4]), int(r[5]))) for r in rows}


def table(head, rows):
    cells = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<div class="scroll"><table><thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table></div>'


def ratio(pair):
    return f"{pair[0]}/{pair[1]}"


def listing(module, cov):
    rows = []
    for number, line in enumerate(module.rstrip().split("\n"), 1):
        if number in cov["executed_lines"]:
            mark = '<td class="hit">● run</td>'
        elif number in cov["missing_lines"]:
            mark = '<td class="miss">○ not run</td>'
        else:
            mark = "<td></td>"
        rows.append(f'<tr><td class="n">{number}</td>{mark}<td class="src">{esc(line)}</td></tr>')
    return ('<div class="scroll" tabindex="0"><table class="code"><thead><tr><th>line</th><th>state</th>'
            f'<th class="src">toy_pricing.py</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def counts(cov):
    return ((cov["lines_covered"], cov["lines_total"]), (cov["branches_covered"], cov["branches_total"]))


def stat(lines, branches, note):
    return (f'<div class="stat"><p>Lines<b>{lines}</b></p><p>Branches<b>{branches}</b></p></div>'
            f"<p>{note}</p>")


def case(run, key, verdict, tone, body):
    return (f'<section class="case" data-run="{run}" data-case="{key}">'
            f'<h3 class="{tone}">{verdict}</h3>{body}</section>')


def toy_cases():
    e = json.loads(read("coverage-demo/evidence.json"))
    module, valid, wrong, extra = e["module"], e["valid"], e["wrong"], e["extra"]
    assert valid["status"] == "improved" and wrong["status"] == "stopped" and "schema_error" in extra
    base = valid["before"]
    bl, bb = map(ratio, counts(base))
    al, ab = map(ratio, counts(valid["after"]))
    wl, wb = map(ratio, counts(wrong["after"]))
    return "".join([
        case("toy", "baseline", "Baseline: one existing test", "",
             stat(bl, bb, "Coverage before any proposal.") + pre(e["existing_test"]) + listing(module, base)),
        case("toy", "accepted", "Accepted: six added cases", "yes",
             stat(f"{bl} → {al}", f"{bb} → {ab}", "All tests passed, nothing covered was lost, coverage rose.")
             + listing(module, valid["after"])
             + f"<details><summary>Proposal JSON</summary>{pre(valid['input'])}</details>"
             + f"<details><summary>Rendered pytest file</summary>{pre(valid['rendered'])}</details>"),
        case("toy", "rejected", "Rejected: two deliberately bad proposals", "no",
             "<h4>1. Wrong expected value (ran, then discarded)</h4>"
             + stat(wl, wb, "Coverage stayed at baseline.") + pre(wrong["input"]) + pre(wrong["failures"][0])
             + "<h4>2. Extra field naming a path (refused before anything ran)</h4>"
             + pre(extra["input"]) + pre(extra["schema_error"])),
    ]), e


def function_source(path, name):
    source = read(path)
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == name)
    return ast.get_source_segment(source, node), node.lineno


def transfer_cases():
    rows = report_rows()
    direct = rows["Direct baseline"]
    direct_new = rows["Direct baseline plus four cases"]
    full = rows["Original project suite"]
    full_new = rows["Original suite plus four cases"]
    positive = json.loads(read("transfer/positive.json"))["cases"]
    wrong_raw = read("transfer/wrong.json")
    head = ["Comparison", "Passing tests", "Lines", "Branches"]

    def row(label, value):
        return [label, value[0], ratio(value[1]), ratio(value[2])]

    def change(label, old, new):
        return [label, f"{old[0]} → {new[0]}", f"{ratio(old[1])} → {ratio(new[1])}",
                f"{ratio(old[2])} → {ratio(new[2])}"]

    scope = "Counts cover all of <code>graph/measure.py</code>, not only <code>regressions</code>."
    cases = table(["Case", "Expected return"],
                  [[f"<code>{esc(c['name'])}</code>", f"<code>{esc(json.dumps(c['expect']))}</code>"] for c in positive])
    return "".join([
        case("transfer", "baseline", "Baseline: before the four cases", "",
             table(head, [row("Direct baseline (one new test)", direct), row("Original project suite", full)])
             + f"<p>{scope}</p>" + pre(read("transfer/baseline/tests/test_existing.py"))),
        case("transfer", "accepted", "Accepted: four added cases", "yes",
             table(head, [change("Direct baseline", direct, direct_new), change("Original project suite", full, full_new)])
             + f"<p>{scope} All {full[0]} original test IDs remained passing.</p>"
             + "<p><strong>Order matters:</strong> the first three cases were already exercised by the existing suite. "
             "<code>lost_coverage</code> was added after the agent saw that full-suite report.</p>" + cases
             + f"<details><summary>All four cases as recorded JSON</summary>{pre(read('transfer/positive.json'))}</details>"),
        case("transfer", "rejected", "Rejected: deliberately wrong expectation", "no",
             "<p>The case describes a line gain but expects <code>[\"candidate failed\"]</code>. The generated "
             "assertion failed and the proposal was rejected, although it executed an additional branch. "
             "The one direct baseline test was retained. The report records no line or branch counts for "
             "this run, so none are shown.</p>" + pre(wrong_raw)),
    ])


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Coverage verifier: two recorded runs</title>
<link rel="icon" href="data:,">
<style>
:root{--paper:#f6f7f4;--ink:#17201d;--soft:#55625d;--rule:#cdd3cd;--yes:#00684a;--no:#a3340e}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.55 Georgia,serif}
main{max-width:960px;margin:auto;padding:32px 20px 48px}
h1{font-size:32px;line-height:1.15;margin:0 0 10px}
h2{font-size:21px;margin:40px 0 12px;padding-top:12px;border-top:2px solid var(--ink)}
h3{font-size:19px;margin:20px 0 12px;padding-left:10px;border-left:5px solid var(--ink)}
h3.yes{border-color:var(--yes);color:var(--yes)}h3.no{border-color:var(--no);color:var(--no)}
h4{font-size:16px;margin:20px 0 8px}
p,li{max-width:72ch}
code,pre,table,.stat b,button{font-family:Consolas,Menlo,monospace;font-variant-numeric:tabular-nums}
.tabs{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
button{font-size:14px;padding:11px 14px;background:#fff;color:var(--ink);border:1px solid var(--soft);cursor:pointer}
button[aria-pressed=true]{background:var(--ink);color:#fff}
:focus-visible{outline:3px solid #1463b8;outline-offset:2px}
.stat{display:flex;flex-wrap:wrap;gap:0 40px}.stat p{margin:0;color:var(--soft)}
.stat b{display:block;font-size:32px;color:var(--ink)}
.scroll{overflow-x:auto;background:#fff;border:1px solid var(--rule);margin:12px 0}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{padding:5px 10px;text-align:left;vertical-align:top;border-bottom:1px solid var(--rule)}
table.code th,table.code td{padding:0 8px;border:0;white-space:pre}
.src{width:100%}.hit{color:var(--yes)}.miss{color:var(--no);font-weight:700;background:#fbeae4}.n{color:var(--soft)}
pre{background:#fff;border:1px solid var(--rule);padding:12px;font-size:13px;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere;max-height:420px;overflow:auto}
summary{cursor:pointer;padding:8px 0}
[hidden]{display:none!important}
@media(max-width:600px){main{padding:20px 12px}h1{font-size:25px}.stat b{font-size:25px}table{font-size:11.5px}th,td{padding:4px 5px}
table.code th,table.code td{padding:0 4px}button{font-size:13px;padding:11px 10px}}
</style></head><body><main>
<h1>Coverage verifier: two recorded runs</h1>
<p>A verifier keeps proposed tests only if they pass, lose no covered line or branch, and raise coverage.
This page shows two separate offline records. Their numbers are not comparable or additive.
Nothing here executes code.</p>

<nav class="tabs" aria-label="Recorded run">
<button type="button" data-pick="run" data-value="toy">Run A: toy pricing fixture</button>
<button type="button" data-pick="run" data-value="transfer">Run B: graph.measure.regressions</button>
</nav>
<div data-intro="toy"><p>An invented pricing module, written by the same agent that wrote the accepted cases.
Recorded @DATE@ on Python @PY@, code at commit <code>@COMMIT@</code>; exhibit commits <code>cc8e2af</code>, <code>a749fbe</code>.</p></div>
<div data-intro="transfer"><p>The verifier's own comparison function, taken from this project, with synthetic measurement records as inputs.
Recorded on Python 3.10; commits <code>6fde44f</code> (report), <code>ac8f677</code> (code).</p>
<details><summary>The target function (graph/measure.py, line @LINE@)</summary>@SOURCE@</details></div>
<nav class="tabs" aria-label="Case">
<button type="button" data-pick="case" data-value="baseline">Baseline</button>
<button type="button" data-pick="case" data-value="accepted">Accepted</button>
<button type="button" data-pick="case" data-value="rejected">Rejected</button>
</nav>
<div aria-live="polite">@CASES@</div>

<h2>Architecture</h2>
<ol>
<li><strong>Measure</strong> the baseline tests under coverage.py. Runs use a temporary copy, except Run B’s original-suite comparison, which runs in the project tree.</li>
<li><strong>Parse</strong> a bounded JSON proposal. Each run has its own hand-written schema; out-of-schema input stops here.</li>
<li><strong>Render</strong> pytest code with a trusted renderer and check it against an AST allowlist.</li>
<li><strong>Measure</strong> again.</li>
<li><strong>Compare</strong> with <code>regressions</code>: an empty list accepts; any reason rejects.</li>
</ol>
<p>In Run B, <code>regressions</code> is both the target under test and the comparison that judged the proposal.</p>

<h2>Limits</h2>
<ul>
<li>Cases were written offline by a coding agent under human direction. No live or paid model was called.</li>
<li>Not blinded or independent: source was read before cases were written.</li>
<li>One toy module and one pure function. This says nothing about generic coverage quality, other repositories or AI accuracy.</li>
<li>Coverage shows that code ran, not that an expected value is right.</li>
<li>Schema and AST checks narrow the input. They are not an operating-system sandbox.</li>
</ul>
</main>
<script>
const state={run:"toy",case:"baseline"};
function show(){
  document.querySelectorAll("[data-pick]").forEach(b=>b.setAttribute("aria-pressed",state[b.dataset.pick]===b.dataset.value));
  document.querySelectorAll("[data-intro]").forEach(d=>d.hidden=d.dataset.intro!==state.run);
  document.querySelectorAll(".case").forEach(s=>s.hidden=s.dataset.run!==state.run||s.dataset.case!==state.case);
}
document.querySelectorAll("[data-pick]").forEach(b=>b.addEventListener("click",()=>{state[b.dataset.pick]=b.dataset.value;show();}));
show();
</script>
</body></html>
"""


def main():
    toy, e = toy_cases()
    source, line = function_source("graph/measure.py", "regressions")
    values = {"DATE": e["captured"], "PY": e["python"], "COMMIT": e["commit"], "LINE": str(line),
              "SOURCE": pre(source), "CASES": toy + transfer_cases()}
    page = re.sub(r"@([A-Z]+)@", lambda m: values[m.group(1)], PAGE)
    out = HERE / "transfer-web" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
