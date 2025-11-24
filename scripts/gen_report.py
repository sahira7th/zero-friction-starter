# scripts/gen_report.py
# Generate an HTML code-hygiene report (Black, isort, Ruff)
# Works on Windows/macOS/Linux, Python 3.8+ (stdlib only)

from __future__ import annotations

import json
import subprocess
from collections import Counter, defaultdict
from datetime import datetime
from html import escape
from pathlib import Path


def sh(args, cwd: Path | None = None):
    """Run a command and return (rc, stdout, stderr) as text."""
    p = subprocess.run(args, text=True, capture_output=True, cwd=cwd)
    return p.returncode, (p.stdout or ""), (p.stderr or "")


def repo_root() -> Path:
    rc, out, _ = sh(["git", "rev-parse", "--show-toplevel"])
    if rc == 0 and out.strip():
        return Path(out.strip())
    # Fallback: assume this file is at repo/scripts/
    return Path(__file__).resolve().parents[1]


REPO = repo_root()


def tool_version(bin_name: str) -> str:
    rc, out, _ = sh([bin_name, "--version"])
    return (out.strip().splitlines()[0] if rc == 0 and out.strip() else f"{bin_name} n/a")


def badge(ok: bool) -> str:
    bg = "#e6ffed" if ok else "#ffe6e6"
    label = "Passed" if ok else "Failed"
    return (
        '<span style="background:'
        + bg
        + ';padding:0.2rem 0.6rem;border-radius:0.5rem">'
        + label
        + "</span>"
    )


# ---- Run tools (against the repo root) ---------------------------------------
b_rc, b_out, _ = sh(["black", "--check", str(REPO)], cwd=REPO)
i_rc, i_out, _ = sh(["isort", "--check-only", str(REPO)], cwd=REPO)

# Ruff twice: JSON for tables + text with --show-source for pretty frames
rj_rc, r_json, rj_err = sh(
    ["ruff", "check", "--output-format", "json", str(REPO)], cwd=REPO
)
rt_rc, r_text, rt_err = sh(["ruff", "check", "--show-source", str(REPO)], cwd=REPO)

# Parse Ruff JSON safely
items: list[dict] = []
if r_json.strip():
    try:
        items = json.loads(r_json)
    except json.JSONDecodeError:
        items = []

# Summaries
ok_black = b_rc == 0
ok_isort = i_rc == 0
ok_ruff = rj_rc == 0
overall_ok = ok_black and ok_isort and ok_ruff
total_ruff = len(items)

# Group issues by file + top rule counts
by_file: dict[str, list[dict]] = defaultdict(list)
for v in items:
    by_file[v.get("filename", "")].append(v)

file_rows = []
for fn, vs in sorted(by_file.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:500]:
    rule_counts = Counter(v.get("code", "") for v in vs)
    top = ", ".join(f"{code}×{rule_counts[code]}" for code in rule_counts.most_common(3))
    file_rows.append(
        "<tr><td class='mono'>{}</td><td>{}</td><td class='mono'>{}</td></tr>".format(
            escape(fn), len(vs), escape(top)
        )
    )
file_table = "\n".join(file_rows) if file_rows else "<tr><td colspan='3'>No violations 🎉</td></tr>"

# Per-issue table (first 300)
issue_rows = "\n".join(
    "<tr>"
    "<td class='mono'>{}</td>"
    "<td>{}</td>"
    "<td>{}</td>"
    "<td class='mono'>{}</td>"
    "<td class='mono'>{}</td>"
    "</tr>".format(
        escape(v.get("filename", "")),
        (v.get("location", {}) or {}).get("row", ""),
        (v.get("location", {}) or {}).get("column", ""),
        escape(v.get("code", "")),
        escape(v.get("message", "")),
    )
    for v in items[:300]
)

# HTML template (double braces are literal CSS braces)
html_tpl = """<!doctype html>
<meta charset="utf-8" />
<title>Code Hygiene Report</title>
<style>
 body{{font-family:system-ui,Arial,sans-serif;margin:2rem;max-width:1200px}}
 header{{display:flex;justify-content:space-between;align-items:center}}
 .mono{{font-family:ui-monospace,Consolas,monospace;white-space:pre-wrap}}
 .kpi{{display:grid;grid-template-columns:repeat(3,1fr);gap:.5rem;margin:1rem 0}}
 .card{{border:1px solid #ddd;border-radius:.5rem;padding:.75rem}}
 table{{width:100%;border-collapse:collapse;margin:1rem 0}}
 th,td{{border:1px solid #e5e7eb;padding:.5rem;text-align:left;vertical-align:top}}
 details summary{{cursor:pointer;font-weight:600}}
</style>

<header>
  <h1>Code Hygiene Report</h1>
  {OVERALL_BADGE}
</header>

<p>
  Generated at {WHEN} UTC<br>
  Scanned path: <span class="mono">{SCAN}</span><br>
  Versions: <span class="mono">{VERSIONS}</span>
</p>

<div class="kpi">
  <div class="card"><b>Black</b><br>{BLACK_BADGE}</div>
  <div class="card"><b>isort</b><br>{ISORT_BADGE}</div>
  <div class="card"><b>Ruff</b><br>{RUFF_BADGE} — {RUFF_COUNT} issues</div>
</div>

<h2>Files with most Ruff issues</h2>
<table>
  <thead><tr><th>File</th><th># Issues</th><th>Top rules</th></tr></thead>
  <tbody>
    {FILE_TABLE}
  </tbody>
</table>

<h2>All issues (first {ISSUE_LIMIT})</h2>
<table>
  <thead><tr><th>File</th><th>Line</th><th>Col</th><th>Rule</th><th>Message</th></tr></thead>
  <tbody>
    {ISSUE_TABLE}
  </tbody>
</table>

<details open>
  <summary>Full Ruff text output (with code frames + help lines)</summary>
  <pre class="mono">{RUFF_TEXT}</pre>
</details>
"""

versions = "{} • {} • {}".format(
    tool_version("black"), tool_version("isort"), tool_version("ruff")
)

html = html_tpl.replace(
    "{OVERALL_BADGE}", badge(overall_ok)
).replace(
    "{WHEN}", escape(datetime.utcnow().isoformat())
).replace(
    "{SCAN}", escape(str(REPO))
).replace(
    "{VERSIONS}", escape(versions)
).replace(
    "{BLACK_BADGE}", badge(ok_black)
).replace(
    "{ISORT_BADGE}", badge(ok_isort)
).replace(
    "{RUFF_BADGE}", badge(ok_ruff)
).replace(
    "{RUFF_COUNT}", str(total_ruff)
).replace(
    "{FILE_TABLE}", file_table
).replace(
    "{ISSUE_LIMIT}", str(min(total_ruff, 300))
).replace(
    "{ISSUE_TABLE}", issue_rows if issue_rows else "<tr><td colspan='5'>No issues 🎉</td></tr>"
).replace(
    "{RUFF_TEXT}", escape(r_text or rt_err)
)

out_path = REPO / "code_hygiene_report.html"
out_path.write_text(html, encoding="utf-8")
print("Wrote", out_path.resolve())
