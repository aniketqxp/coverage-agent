"""Write transfer-web/index.html from committed records. Runs no tests and no coverage."""

import ast
import html
import json
import re
import subprocess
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
    return f'<div class="scroll"><table class="grid"><thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table></div>'


def ratio(pair):
    return f"{pair[0]}/{pair[1]}"


def counts(cov):
    return ((cov["lines_covered"], cov["lines_total"]), (cov["branches_covered"], cov["branches_total"]))


def hero(label, lines, branches):
    """Before and after ratios, large. lines and branches are (before, after) strings."""
    cells = "".join(f"<div>{name}<b><s>{old}</s> → <em>{new}</em></b></div>"
                    for name, (old, new) in (("Lines run", lines), ("Branches taken", branches)))
    return f'<div class="hero"><p>{label}</p><div class="result">{cells}</div></div>'


def flow(steps):
    items = "".join(f"<li><strong>{title}</strong>{text}</li>" for title, text in steps)
    return f'<h2>Run flow</h2><ol class="flow">{items}</ol>'


def examples(yes_title, yes_body, no_title, no_body):
    return ('<h2>Accepted and rejected examples</h2><div class="pair">'
            f'<section><p class="verdict yes">Accepted</p><h3>{yes_title}</h3>{yes_body}</section>'
            f'<section><p class="verdict no">Rejected</p><h3>{no_title}</h3>{no_body}</section></div>')


def details(summary, text):
    return f"<details><summary>{summary}</summary>{pre(text)}</details>"


def listing(module, before, after):
    def mark(number, cov):
        if number in cov["executed_lines"]:
            return '<td class="hit" title="run">●</td>'
        if number in cov["missing_lines"]:
            return '<td class="miss" title="not run">○</td>'
        return "<td></td>"

    def branch(number, cov):
        taken = sum(b[0] == number for b in cov["executed_branches"])
        total = taken + sum(b[0] == number for b in cov["missing_branches"])
        if not total:
            return "<td></td>"
        return f'<td class="{"hit" if taken == total else "miss"}">{taken}/{total}</td>'

    rows = []
    for number, line in enumerate(module.rstrip().split("\n"), 1):
        new = number in before["missing_lines"] and number in after["executed_lines"]
        rows.append(f'<tr{" class=new" if new else ""}><th>{number}</th>{mark(number, before)}{branch(number, before)}'
                    f'{mark(number, after)}{branch(number, after)}<td class="src">{esc(line)}</td></tr>')
    return ('<div class="scroll" tabindex="0"><table class="code"><thead><tr><th rowspan="2">line</th>'
            '<th colspan="2">before</th><th colspan="2">after</th><th rowspan="2" class="src">toy_pricing.py</th></tr>'
            f'<tr><th>run</th><th>br.</th><th>run</th><th>br.</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            '<p class="soft"><span class="hit">●</span> run, <span class="miss">○</span> not run, “br.” branches taken '
            'of possible. Shaded lines ran only with the accepted cases.</p>')


def toy_run():
    e = json.loads(read("coverage-demo/evidence.json"))
    valid, wrong, extra = e["valid"], e["wrong"], e["extra"]
    assert valid["status"] == "improved" and wrong["status"] == "stopped" and "schema_error" in extra
    bl, bb = map(ratio, counts(valid["before"]))
    al, ab = map(ratio, counts(valid["after"]))
    wl, wb = map(ratio, counts(wrong["after"]))
    page = (
        '<p class="target"><span>Target</span><code>toy_pricing.py</code>: an invented pricing module with '
        '<code>shipping_cost</code> and <code>discount_percent</code>, written by the same agent that wrote the accepted cases.</p>'
        + hero("Accepted proposal, recorded before → after", (bl, al), (bb, ab))
        + flow([("1. Baseline", f"One existing test. Lines {bl}, branches {bb}."),
                ("2. Proposed cases", "Six cases as bounded JSON, written offline."),
                ("3. Test and verify", "Trusted code renders pytest and runs it in a temporary copy."),
                ("4. Accept or reject", "All pass, nothing covered is lost, coverage rises: keep. Otherwise discard.")])
        + examples(
            "Six cases aimed at unrun branches",
            f"<p>Lines {bl} → {al}, branches {bb} → {ab}.</p>"
            + details("Proposal JSON", valid["input"]) + details("Rendered pytest file", valid["rendered"]),
            "A 1 kg parcel expected to cost 9",
            f"<p>Deliberately wrong: the cost is 5. It ran, failed and was discarded. Coverage stayed {wl} lines, {wb} branches.</p>"
            + pre("assert 5 == 9\n +  where 5 = shipping_cost(1)") + details("Proposal JSON", wrong["input"])
            + "<p>A second bad proposal added a path field and was refused before anything ran.</p>"
            + details("Refused JSON and schema error", extra["input"].strip() + "\n\n" + extra["schema_error"]))
        + "<h2>Line by line</h2>" + listing(e["module"], valid["before"], valid["after"])
        + details("The one existing test", e["existing_test"])
        + f'<p class="soft">Recorded {e["captured"]} on Python {e["python"]}, code at commit <code>{e["commit"]}</code>; '
        'exhibit commits <code>cc8e2af</code>, <code>a749fbe</code>.</p>')
    return f'<section data-run="toy" aria-label="Run A">{page}</section>'


def function_source(path, name):
    source = read(path)
    node = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == name)
    return ast.get_source_segment(source, node), node.lineno


def quality_section():
    """Fixed mutant diagnostic, parsed from the committed report at 6530f71. Nothing is re-run."""
    doc = subprocess.run(["git", "show", "6530f71:docs/TEST-QUALITY-EVIDENCE.md"], cwd=ROOT,
                         capture_output=True, encoding="utf-8", check=True).stdout
    cov = re.search(
        r"direct baseline: (\d+) passing test, (\d+/\d+) lines and (\d+/\d+) branches\. "
        r"With the recorded proposal: (\d+) passing tests, (\d+/\d+) lines and (\d+/\d+) branches, accepted\. "
        r"With the weak proposal: (\d+) passing tests, (\d+/\d+) lines and (\d+/\d+) branches, accepted", doc).groups()
    matrix = re.findall(r"^\| ([^|]+?) \| (Survived|Detected) \| (Survived|Detected) \| (Survived|Detected) \|$", doc, re.M)
    assert len(matrix) == 5, "mutant table changed"
    # Display order: baseline, one-case (weak), four-case (recorded). Report order is baseline, recorded, weak.
    groups = [("Baseline", "1 direct test", cov[1:3], 1), ("One-case proposal", "line_gain only, accepted", cov[7:9], 3),
              ("Four-test proposal", "recorded cases, accepted", cov[4:6], 2)]
    assert [sum(row[g[3]] == "Detected" for row in matrix) for g in groups] == [0, 2, 4]

    def bar(name, value):
        covered, total = map(int, value.split("/"))
        return (f'<p class="meter">{name} <b>{value}</b><span aria-hidden="true">'
                f'<i style="width:{100 * covered / total:.2f}%"></i></span></p>')

    cards = ""
    for title, note, (lines, branches), column in groups:
        caught = sum(row[column] == "Detected" for row in matrix)
        dots = "".join(f'<i class="{"on" if row[column] == "Detected" else ""}"></i>' for row in matrix)
        cards += (f'<div class="card"><h3>{title}</h3><p class="soft">{note}</p>'
                  f'<p class="label">Code that ran</p>{bar("Lines", lines)}{bar("Branches", branches)}'
                  f'<p class="label">Authored faults caught</p><p class="score">{caught}/5</p>'
                  f'<p class="dots" aria-hidden="true">{dots}</p></div>')

    def cell(value):
        return f'<span class="{"hit" if value == "Detected" else "miss"}">{value}</span>'

    rows = [[esc(r[0]), cell(r[1]), cell(r[3]), cell(r[2])] for r in matrix]
    missed = [r[0] for r in matrix if set(r[1:]) == {"Survived"}]
    assert missed == ["Ignore missing or failing baseline tests"]
    return ('<div id="quality"><h2>Coverage is not fault detection</h2>'
            '<p>Coverage says which code ran. To see whether tests notice wrong behaviour, five deliberate faults '
            '(mutants) were planted in <code>regressions</code>, one at a time.</p>'
            f'<div class="cards">{cards}</div>'
            '<p class="soft">Coverage counts are the direct test plus each proposal, over all of '
            '<code>graph/measure.py</code>. Fault counts are each group run <strong>alone</strong>; a combined '
            'mutant run was not measured.</p>'
            '<div class="missed"><strong>Missed by all three: the baseline-test regression.</strong> With the check '
            'for missing or failing baseline tests switched off, every group still passed, including the four-test '
            'proposal.</div>'
            + table(["Planted fault", "Baseline", "One case", "Four tests"], rows)
            + '<p>The one-case proposal was accepted on a branch gain alone (4/18 → 5/18; lines stayed 23/59).</p>'
            '<p class="soft"><strong>Scope:</strong> one function, five hand-picked faults. The same agent wrote the '
            'cases and the faults, knowing the implementation: nonblind, not independent. This does not estimate real '
            'defect detection, is not a score for the 64-test project suite, and is not used as an acceptance gate. '
            'Recorded on Python 3.13.7; commits <code>c423ad4</code> (replay), <code>6530f71</code> (report).</p></div>')


def transfer_run():
    rows = report_rows()
    direct, direct_new = rows["Direct baseline"], rows["Direct baseline plus four cases"]
    full, full_new = rows["Original project suite"], rows["Original suite plus four cases"]
    positive = json.loads(read("transfer/positive.json"))["cases"]
    source, line = function_source("graph/measure.py", "regressions")
    cases = table(["Case", "Expected return"],
                  [[f"<code>{esc(c['name'])}</code>", f"<code>{esc(json.dumps(c['expect']))}</code>"] for c in positive])

    def pair(old, new, i):
        return ratio(old[i]), ratio(new[i])

    page = (
        f'<p class="target"><span>Target</span><code>graph.measure.regressions(before, after)</code>: this project\'s own '
        'accept/reject comparison, fed synthetic measurement records.</p>'
        + hero(f"Original project suite, {full[0]} → {full_new[0]} passing tests", pair(full, full_new, 1), pair(full, full_new, 2))
        + '<div class="second">' + hero(f"Separate direct baseline, {direct[0]} → {direct_new[0]} passing tests",
                                        pair(direct, direct_new, 1), pair(direct, direct_new, 2)) + "</div>"
        + '<p class="soft">Counts cover all of <code>graph/measure.py</code>, not only <code>regressions</code>. '
        f'All {full[0]} original test IDs remained passing. '
        '<a href="#quality">Did the added coverage catch faults?</a></p>'
        + flow([("1. Baseline", f"Measured twice: a {direct[0]}-test direct file and the {full[0]}-test project suite."),
                ("2. Proposed cases", "Four cases as bounded JSON, written offline."),
                ("3. Test and verify", "Trusted code renders pytest; coverage and test outcomes are compared."),
                ("4. Accept or reject", "All pass, nothing covered is lost, coverage rises: keep. Otherwise reject.")])
        + examples(
            "Four cases",
            cases + "<p><strong>Order matters:</strong> the existing suite already exercised the first three. "
            "<code>lost_coverage</code> was added after the agent saw the full-suite report.</p>"
            + details("All four cases as recorded JSON", read("transfer/positive.json")),
            "A line gain expected to report failure",
            "<p>Deliberately wrong: it expects <code>[\"candidate failed\"]</code>. The generated assertion failed and "
            "the proposal was rejected, although it executed an additional branch. The one direct baseline test was "
            "retained.</p><p>The report records no line or branch counts for this run, so none are shown.</p>"
            + details("Proposal JSON", read("transfer/wrong.json")))
        + quality_section()
        + f"<h2>The target function</h2><p class=\"soft\">graph/measure.py, from line {line}. Per-line results were not "
        "recorded for this run, so none are marked.</p>" + f'<div class="source">{pre(source)}</div>'
        + details("Direct baseline test", read("transfer/baseline/tests/test_existing.py"))
        + '<p class="soft">Recorded on Python 3.10; commits <code>6fde44f</code> (report), <code>ac8f677</code> (code).</p>')
    return f'<section data-run="transfer" aria-label="Run B">{page}</section>'


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Coverage verifier: recorded replay of two runs</title>
<link rel="icon" href="data:,">
<style>
:root{--paper:#f6f7f4;--ink:#17201d;--soft:#55625d;--rule:#cdd3cd;--hit:#00684a;--miss:#b23a10;--new:#e1efe4}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.55 "Sitka Text",Georgia,serif}
main{max-width:1080px;margin:auto;padding:32px 24px 56px}
h1{font-size:34px;line-height:1.15;margin:0 0 8px}
h2{font-size:21px;margin:40px 0 12px;padding-top:12px;border-top:2px solid var(--ink)}
h3{font-size:17px;margin:8px 0}
p{margin:0 0 12px;max-width:72ch}
code,pre,table,button,.result b{font-family:"Cascadia Mono",Consolas,monospace;font-variant-numeric:tabular-nums}
code{font-size:.88em;overflow-wrap:anywhere}
.soft{color:var(--soft);font-size:15px}
.replay{border:2px solid var(--ink);background:#fff;padding:12px 16px;margin:16px 0;max-width:none}
.replay strong{display:block;font-size:19px}
.runs{display:grid;grid-template-columns:1fr 1fr;gap:8px}
button{font-size:14px;text-align:left;padding:12px 16px;background:#fff;color:var(--ink);border:1px solid var(--soft);cursor:pointer}
button b{display:block;font-size:16px}
button[aria-pressed=true]{background:var(--ink);color:#fff}
:focus-visible{outline:3px solid #1463b8;outline-offset:2px}
.target{margin:20px 0 8px;max-width:none}
.target span{display:inline-block;border:1px solid var(--ink);padding:0 8px;margin-right:10px;font-size:14px}
.hero>p{margin:8px 0 0;color:var(--soft);font-size:15px}
.result{display:flex;flex-wrap:wrap;gap:4px 56px;margin:0 0 8px}
.result div{font-size:15px;color:var(--soft)}
.result b{display:block;font-size:42px;line-height:1.2;color:var(--ink);white-space:nowrap}
.second .result b{font-size:26px}
.result s{text-decoration:none;color:var(--miss)}.result em{font-style:normal;color:var(--hit)}
.flow{display:grid;grid-template-columns:repeat(4,1fr);list-style:none;margin:0;padding:0;border:1px solid var(--rule);background:#fff}
.flow li{padding:14px 16px;border-left:1px solid var(--rule);font-size:15px}
.flow li:first-child{border:0}
.flow strong{display:block;font-size:17px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:start}
.pair>section{min-width:0}
.verdict{font-weight:700;padding-left:10px;border-left:5px solid;margin:0}
.verdict.yes{border-color:var(--hit);color:var(--hit)}.verdict.no{border-color:var(--miss);color:var(--miss)}
.scroll{overflow-x:auto;background:#fff;border:1px solid var(--rule);margin:8px 0 12px}
table{border-collapse:collapse;width:100%;font-size:14px}
.grid th,.grid td{padding:5px 10px;text-align:left;vertical-align:top;border-bottom:1px solid var(--rule)}
.code{line-height:1.7}.code th,.code td{padding:0 8px;text-align:center;white-space:pre}
.code thead th{border-bottom:1px solid var(--rule)}.code tbody th{color:var(--soft);font-weight:400}
.code .src{text-align:left;width:100%;border-left:1px solid var(--rule)}
.grid td:first-child code{white-space:nowrap;overflow-wrap:normal}
.source pre{max-height:none}
@media(max-width:760px){.grid td:first-child{font-size:11px}}
.hit{color:var(--hit)}.miss{color:var(--miss);font-weight:700}tr.new{background:var(--new)}
pre{background:#fff;border:1px solid var(--rule);padding:12px;margin:0 0 12px;font-size:13px;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere;max-height:440px;overflow:auto}
summary{cursor:pointer;padding:8px 0;font-size:15px}
[hidden]{display:none!important}
a{color:inherit}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:12px 0}
.card{background:#fff;border:1px solid var(--rule);padding:14px 16px;min-width:0}
.card h3{margin:0}.card p{margin:0 0 6px}
.label{font-weight:700;font-size:15px;border-top:1px solid var(--rule);padding-top:8px;margin-top:10px!important}
.meter{font-size:14px}.meter b{float:right;font-family:"Cascadia Mono",Consolas,monospace}
.meter span{display:block;height:8px;background:#e6e9e4;clear:both}.meter i{display:block;height:100%;background:var(--soft)}
.score{font:600 44px/1.1 "Cascadia Mono",Consolas,monospace}
.dots{display:flex;gap:6px}.dots i{width:28px;height:28px;border:2px dashed var(--miss)}.dots i.on{background:var(--hit);border:2px solid var(--hit)}
.missed{border:2px solid var(--miss);background:#fff;padding:12px 16px;margin:12px 0}
.missed strong{display:block;color:var(--miss)}
@media(max-width:760px){main{padding:20px 14px}h1{font-size:27px}.result{gap:4px 28px}.result b{font-size:30px}.second .result b{font-size:21px}
.runs,.flow,.pair,.cards{grid-template-columns:minmax(0,1fr)}.flow li{border-left:0;border-top:1px solid var(--rule)}
.code{font-size:11.5px}.code th,.code td{padding:0 3px}.grid{font-size:12px}.grid th,.grid td{padding:4px 6px}}
</style></head><body><main>
<h1>Coverage verifier: proposed tests, accepted or rejected</h1>
<p>A proposal is kept only if its tests pass, no covered line or branch is lost, and coverage rises.</p>
<p class="replay"><strong>Recorded replay. Nonblind evidence.</strong>
Results were recorded offline; this page executes no tests and calls no model. A coding agent wrote the cases
after reading the source, so neither run is a blinded or independent evaluation.</p>
<nav class="runs" aria-label="Recorded run">
<button type="button" data-pick="toy"><b>Run A</b>Toy pricing fixture</button>
<button type="button" data-pick="transfer"><b>Run B</b>graph.measure.regressions</button>
</nav>
<p class="soft">Two separate records with different scopes. Their numbers are not comparable or additive.</p>
@RUNS@

<h2>Architecture</h2>
<p><code>JSON proposal → schema check → trusted renderer → AST allowlist → pytest with coverage → regressions → accept or reject</code></p>
<p>Each run has its own hand-written schema. Out-of-schema input stops before anything runs. An empty reason list from
<code>regressions</code> accepts; any reason rejects. In Run B it is both the target under test and the judge.</p>
<h2>Methodology and limits</h2>
<ul>
<li>Cases were written offline by a coding agent under human direction. No live or paid model was called.</li>
<li>Tests run in a temporary copy, except Run B’s original-suite comparison, which runs in the project tree.</li>
<li>One toy module and one pure function. This says nothing about generic coverage quality, other repositories or AI accuracy.</li>
<li>Coverage shows that code ran, not that an expected value is right.</li>
<li>Schema and AST checks narrow the input. They are not an operating-system sandbox.</li>
</ul>
</main>
<script>
const buttons=document.querySelectorAll("[data-pick]");
function show(run){
  buttons.forEach(b=>b.setAttribute("aria-pressed",b.dataset.pick===run));
  document.querySelectorAll("[data-run]").forEach(s=>s.hidden=s.dataset.run!==run);
}
buttons.forEach(b=>b.addEventListener("click",()=>show(b.dataset.pick)));
show("transfer");
</script>
</body></html>
"""


def main():
    page = PAGE.replace("@RUNS@", toy_run() + transfer_run())
    out = HERE / "transfer-web" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
