"""Re-run the recorded proposals offline and write evidence.json and index.html."""

import html
import json
import platform
import subprocess
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from graph.cases import CaseError, CaseWriter, parse_cases, render  # noqa: E402
from graph.graph import FIXTURE, run_workflow  # noqa: E402
from graph.writers import ScriptedWriter  # noqa: E402
from main import DEMO_PROPOSALS  # noqa: E402


def counts(c):
    return {"lines": [c["lines_covered"], c["lines_total"]],
            "branches": [c["branches_covered"], c["branches_total"]]}


def run_file(name):
    raw = (ROOT / "proposals" / name).read_bytes()
    try:
        parse_cases(raw)
    except CaseError as error:
        return {"file": name, "input": raw.decode(), "schema_error": str(error)}
    result = run_workflow(CaseWriter.from_file(ROOT / "proposals" / name), max_attempts=1)
    return {"file": name, "input": raw.decode(), "rendered": render(parse_cases(raw)).content,
            "status": result["status"], "failures": result["failures"],
            "before": result["baseline"]["coverage"], "after": result["current"]["coverage"]}


def collect():
    scripted = run_workflow(ScriptedWriter(DEMO_PROPOSALS))
    commit = subprocess.run(["git", "log", "-1", "--format=%h", "--", "graph", "proposals", "fixtures"],
                            cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    return {
        "captured": date.today().isoformat(), "python": platform.python_version(), "commit": commit,
        "module": (FIXTURE / "toy_pricing.py").read_text(encoding="utf-8"),
        "existing_test": (FIXTURE / "tests" / "test_existing.py").read_text(encoding="utf-8"),
        "wrong": run_file("negative_wrong_expectation.json"),
        "extra": run_file("negative_extra_field.json"),
        "valid": run_file("agent_cases.json"),
        "scripted": {"before": counts(scripted["baseline"]["coverage"]),
                     "after": counts(scripted["current"]["coverage"]),
                     "attempts": [r["accepted"] for r in scripted["history"]]},
    }


def esc(text):
    return html.escape(text, quote=False)


def mark(number, coverage):
    if number in coverage["executed_lines"]:
        return '<td class="hit" title="run">●</td>'
    if number in coverage["missing_lines"]:
        return '<td class="miss" title="not run">○</td>'
    return "<td></td>"


def branch(number, coverage):
    taken = sum(b[0] == number for b in coverage["executed_branches"])
    total = taken + sum(b[0] == number for b in coverage["missing_branches"])
    if not total:
        return "<td></td>"
    return f'<td class="{"hit" if taken == total else "miss"}">{taken}/{total}</td>'


def listing(evidence):
    before, after = evidence["valid"]["before"], evidence["valid"]["after"]
    rows = []
    for number, line in enumerate(evidence["module"].rstrip().split("\n"), 1):
        new = number in before["missing_lines"] and number in after["executed_lines"]
        rows.append(
            f'<tr{" class=new" if new else ""}><th>{number}</th>{mark(number, before)}{branch(number, before)}'
            f'{mark(number, after)}{branch(number, after)}<td class="src">{esc(line)}</td></tr>')
    return "\n".join(rows)


def ratio(pair):
    return f"{pair[0]}/{pair[1]}"


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Toy test-generation loop: recorded run</title>
<link rel="icon" href="data:,">
<style>
:root{--paper:#f6f7f4;--ink:#17201d;--soft:#55625d;--rule:#cdd3cd;--hit:#00684a;--miss:#b23a10;--new:#e1efe4}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.55 "Sitka Text",Georgia,serif}
main{max-width:1180px;margin:auto;padding:40px 24px 56px}
h1{font-size:34px;line-height:1.15;margin:0 0 8px}
h2{font-size:21px;margin:48px 0 12px;padding-top:12px;border-top:2px solid var(--ink)}
h3{font-size:17px;margin:0 0 8px}
p{margin:0 0 12px;max-width:70ch}
code,pre,table,.num{font-family:"Cascadia Mono",Consolas,monospace;font-variant-numeric:tabular-nums}
code{font-size:.88em}
.soft{color:var(--soft)}
.result{display:flex;flex-wrap:wrap;gap:8px 48px;margin:24px 0}
.result div{font-size:15px;color:var(--soft)}
.result b{display:block;font:600 40px/1.2 "Cascadia Mono",Consolas,monospace;color:var(--ink)}
.result s{text-decoration:none;color:var(--miss)}
.result em{font-style:normal;color:var(--hit)}
.flow{display:grid;grid-template-columns:repeat(4,1fr);list-style:none;margin:0;padding:0;border:1px solid var(--rule);background:#fff}
.flow li{padding:14px 16px;border-left:1px solid var(--rule);font-size:15px}
.flow li:first-child{border:0}
.flow strong{display:block;font-size:17px}
.split{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:32px;align-items:start}
.scroll{overflow-x:auto;background:#fff;border:1px solid var(--rule)}
table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.7}
th,td{padding:0 8px;text-align:center;white-space:pre}
thead th{font-weight:600;border-bottom:1px solid var(--rule);padding:6px 8px}
tbody th{color:var(--soft);font-weight:400}
.src{text-align:left;border-left:1px solid var(--rule);width:100%}
.hit{color:var(--hit)}.miss{color:var(--miss);font-weight:700}
tr.new{background:var(--new)}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:start}
.pair>section{min-width:0}
pre{margin:0 0 12px;padding:14px;background:#fff;border:1px solid var(--rule);font-size:13px;line-height:1.55;white-space:pre-wrap;overflow-wrap:anywhere}
.verdict{font-weight:700;padding-left:10px;border-left:5px solid}
.no{border-color:var(--miss);color:var(--miss)}.yes{border-color:var(--hit);color:var(--hit)}
ul{padding-left:20px;max-width:78ch}
@media(max-width:800px){main{padding:24px 14px}h1{font-size:27px}.result b{font-size:31px}
.flow,.split,.pair{grid-template-columns:minmax(0,1fr)}.flow li{border-left:0;border-top:1px solid var(--rule)}
table{font-size:12px}th,td{padding:0 4px}}
</style></head><body><main>
<h1>Toy test-generation loop: one recorded run</h1>
<p>A coding agent proposed test cases as JSON for an invented 17-statement pricing module.
The loop rendered them, ran them, and kept them only because every test passed and coverage rose.</p>
<div class="result">
<div>Lines run<b><s>@LB@</s> → <em>@LA@</em></b></div>
<div>Branches taken<b><s>@BB@</s> → <em>@BA@</em></b></div>
</div>

<h2>The flow</h2>
<ol class="flow">
<li><strong>1. Audit</strong>Run the one existing test under coverage.py. Result: lines @LB@, branches @BB@.</li>
<li><strong>2. Proposal</strong>Read one JSON document. Anything outside the schema stops here, before execution.</li>
<li><strong>3. Test</strong>Trusted code renders a pytest file, checks it against an AST allowlist, and runs it in a temporary copy.</li>
<li><strong>4. Verify</strong>Keep it only if all tests pass, no covered line or branch is lost, and coverage rises. Otherwise delete it.</li>
</ol>

<h2>What the accepted proposal changed</h2>
<div class="split">
<div class="scroll"><table>
<thead><tr><th rowspan="2">line</th><th colspan="2">before</th><th colspan="2">after</th><th rowspan="2" class="src">toy_pricing.py</th></tr>
<tr><th>run</th><th>br.</th><th>run</th><th>br.</th></tr></thead>
<tbody>
@LISTING@
</tbody></table></div>
<div>
<p><span class="hit">●</span> run &nbsp; <span class="miss">○</span> not run<br>
“br.” is branches taken out of branches possible at that line. Shaded lines ran only after the proposal. <code>def</code> lines count as run because importing the module executes them.</p>
<p>The one test that existed before:</p>
<pre>@EXISTING@</pre>
</div></div>

<h2>A rejected proposal, then a valid one</h2>
<div class="pair">
<section><h3>Wrong expectation</h3>
<p class="verdict no">Discarded after running. Coverage stayed @WL@ lines, @WB@ branches.</p>
<pre>@WRONG@</pre>
<p>A 1 kg parcel costs 5, and the case expected 9. pytest reported:</p>
<pre>@ASSERT@</pre>
<p>This case is wrong on purpose.</p>
<h3>Extra field naming a path</h3>
<p class="verdict no">Rejected before anything ran.</p>
<pre>@EXTRA@</pre>
<pre>@SCHEMA@</pre>
<p>Also wrong on purpose.</p></section>
<section><h3>Six cases aimed at the unrun branches</h3>
<p class="verdict yes">Accepted on its first run.</p>
<pre>@VALID@</pre>
<p>What the trusted renderer turned it into:</p>
<pre>@RENDERED@</pre></section>
</div>

<h2>The JSON boundary</h2>
<ul>
<li>Top level: exactly <code>schema_version</code>, <code>source</code>, <code>cases</code>. 4096 bytes and 1–10 cases at most.</li>
<li>Each case: <code>name</code>, <code>function</code>, <code>args</code>, <code>expect</code>. Only <code>shipping_cost</code> and <code>discount_percent</code>.</li>
<li>Arguments are typed numbers within ±1,000,000, or booleans. The expectation is a returned number or <code>ValueError</code>.</li>
<li>No field can carry Python, a path or an import. <code>source</code> is self-declared and not verified.</li>
</ul>

<h2>What this does not show</h2>
<ul>
<li><strong>No arbitrary repositories.</strong> The workflow has no repository argument, and the case schema lists two toy functions by hand. Real dependencies, fixtures, objects and state are not supported.</li>
<li><strong>Not a sandbox.</strong> Tests run as a normal process under the current user. Real code would need OS-level isolation.</li>
<li><strong>No claim about AI accuracy.</strong> The same agent (Claude) wrote the module and the accepted cases, with the source in view. One small module is one example.</li>
<li><strong>No live model call.</strong> The paid Agent SDK path exists, needs explicit opt-in, and was not run.</li>
<li>Full coverage means each line and branch ran. It does not mean the pricing rules are right.</li>
</ul>

<h2>Reproduce</h2>
<p>Separate offline demo with a hand-written writer: @SB@ lines and @SBB@ branches before, @SA@ and @SAB@ after, with its first proposal discarded.</p>
<pre>py -3.13 main.py --cases proposals/agent_cases.json
py -3.13 main.py
py -3.13 coverage-demo/build.py</pre>
<p class="soft">Page generated @DATE@ by re-running these proposals on Python @PY@, code at commit <code>@COMMIT@</code>. Raw values: <a href="evidence.json">evidence.json</a>.</p>
</main></body></html>
"""


def page(e):
    valid, wrong = e["valid"], e["wrong"]
    before, after = counts(valid["before"]), counts(valid["after"])
    stayed = counts(wrong["after"])
    message = wrong["failures"][0]
    assert "assert 5 == 9" in message
    values = {
        "LB": ratio(before["lines"]), "LA": ratio(after["lines"]),
        "BB": ratio(before["branches"]), "BA": ratio(after["branches"]),
        "WL": ratio(stayed["lines"]), "WB": ratio(stayed["branches"]),
        "SB": ratio(e["scripted"]["before"]["lines"]), "SBB": ratio(e["scripted"]["before"]["branches"]),
        "SA": ratio(e["scripted"]["after"]["lines"]), "SAB": ratio(e["scripted"]["after"]["branches"]),
        "DATE": e["captured"], "PY": e["python"], "COMMIT": e["commit"],
        "LISTING": listing(e), "EXISTING": esc(e["existing_test"].strip()),
        "WRONG": esc(wrong["input"].strip()), "ASSERT": "assert 5 == 9\n +  where 5 = shipping_cost(1)",
        "EXTRA": esc(e["extra"]["input"].strip()), "SCHEMA": esc(e["extra"]["schema_error"]),
        "VALID": esc(valid["input"].strip()), "RENDERED": esc(valid["rendered"].strip()),
    }
    out = PAGE
    for key, value in values.items():
        out = out.replace(f"@{key}@", value)
    return out


def main():
    e = collect()
    # Fail instead of publishing a page whose story no longer matches the runs.
    assert e["valid"]["status"] == "improved" and e["wrong"]["status"] == "stopped"
    assert "schema_error" in e["extra"] and e["scripted"]["attempts"] == [False, True]
    (HERE / "evidence.json").write_text(json.dumps(e, indent=1) + "\n", encoding="utf-8", newline="\n")
    (HERE / "index.html").write_text(page(e), encoding="utf-8", newline="\n")
    print("lines", counts(e["valid"]["before"]), "->", counts(e["valid"]["after"]), "commit", e["commit"])


if __name__ == "__main__":
    main()
