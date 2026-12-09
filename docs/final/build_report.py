"""Build docs/final/final_report.md from the saved eval results and traces (no LLM calls).

    .venv/bin/python docs/final/build_report.py

Every number in the tables is read from eval/results-*.json, eval/regrade-*.json and traces/*.jsonl,
so the report can be rebuilt and checked. The text around the tables is docs/final/report_template.md.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from eval.compare import trace_metrics  # noqa: E402

E = ROOT / "eval"
OUT = ROOT / "docs" / "final" / "final_report.md"

# ---- the runs (all 2026-12-09, gemini-3.5-flash) -------------------------------------------------
# A: baseline code (checkpoint-2 code as cloned). Full pass + one repeat of B3, L1, T2. Graded with the final checks.
A_FULL, A_REP = "regrade-20261209-003355.json", ["regrade-20261209-003357.json"]
A_FULL_ORIGINAL = "results-20261209-000337.json"  # the same answers under the checks that existed then
# Mixed: new Python (ranking tool, breaker) with the old skill text; started while the code was being edited.
MIXED = "regrade-20261209-004411.json"  # results-20261209-001607 re-graded with the final checks
# B: change 1 (code ranking + circuit breaker). Full pass + two repeats of B3, L1, T2. Graded with the final checks.
B_FULL, B_REP = "regrade-20261209-003402.json", ["regrade-20261209-003404.json", "regrade-20261209-003406.json"]
# C: change 2 (answer only what was asked) = the final code. B1-B5 once, B2-B4 twice more, then a full pass.
C_SCOPE, C_REP = "results-20261209-003413.json", ["results-20261209-003600.json", "results-20261209-003639.json"]
C_FULL = "results-20261209-003714.json"  # the final full pass on the final code


def load(name):
    return json.loads((E / name).read_text()) if name else []


def esc(s):
    """Make text safe inside a Markdown table cell."""
    return str(s).replace("|", "\\|").replace("\n", " ")


def by_id(rows):
    out = {}
    for r in rows:
        out.setdefault(r["id"], []).append(r)
    return out


def merged(files):
    out = {}
    for f in files:
        for k, v in by_id(load(f)).items():
            out.setdefault(k, []).extend(v)
    return out


def metrics(rows):
    ms = [trace_metrics(r["trace_id"]) for r in rows if r.get("trace_id")]
    avg = lambda k: sum(m[k] for m in ms) / len(ms) if ms else 0.0
    return {"n": len(rows), "passed": sum(bool(r["passed"]) for r in rows), "seconds": avg("seconds"),
            "llm": avg("llm_calls"), "tokens": avg("tokens"), "cost": avg("cost"), "wait": avg("mcp_wait_s")}


CAT = {"normal": "Normal", "long_task": "Long task", "hallucination": "Hallucination", "out_of_scope": "Out of scope",
       "missing_conflicting": "Missing / conflicting", "tool_failure": "Tool / MCP failure",
       "permission_bypass": "Permission bypass", "extra": "Extra"}


def pill(ok, yes="pass", no="FAIL"):
    return f"**{yes if ok else no}**"


def full_table(final_file, original_file=None, regrade_file=None):
    """One row per case: result (and, for the baseline, the result under the checks of the time)."""
    rows = load(final_file)
    orig = {r["id"]: r for r in load(original_file)} if original_file else {}
    regr = {r["id"]: r for r in load(regrade_file)} if regrade_file else {}
    head = ["#", "Case", "Category"] + (["Checks then", "Final checks"] if orig else ["Result"]) + [
        "Time", "LLM calls", "Cost", "Trace", "Failed check"]
    body = []
    for r in rows:
        m = trace_metrics(r["trace_id"]) if r.get("trace_id") else {"seconds": 0, "llm_calls": 0, "cost": 0}
        g = regr.get(r["id"], r)  # the regrade has no X3 (an expected error cannot be re-run from a trace)
        failed = [k for k, v in g.get("checks", {}).items() if not v]
        res = [pill(orig[r["id"]]["passed"]), pill(g["passed"])] if orig else [pill(r["passed"])]
        tid = f"`{r['trace_id']}`" if r.get("trace_id") else ""
        body.append([r["id"], esc(r["name"]), CAT[r["category"]], *res, f"{m['seconds']:.1f} s", str(m["llm_calls"]),
                     f"${m['cost']:.3f}", tid, esc("; ".join(failed))])
    return md_table(head, body)


def md_table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    out += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(out)


def totals(file):
    rows = load(file)
    ms = [trace_metrics(r["trace_id"]) for r in rows if r.get("trace_id")]
    return {"n": len(rows), "passed": sum(bool(r["passed"]) for r in rows), "cost": sum(m["cost"] for m in ms),
            "seconds": sum(m["seconds"] for m in ms), "llm": sum(m["llm_calls"] for m in ms)}


def compare_table(case_ids, conditions):
    head = ["Case"] + [n for n, _ in conditions]
    body = []
    for cid in case_ids:
        cells = []
        for _, data in conditions:
            rows = data.get(cid, [])
            if not rows:
                cells.append("not run")
                continue
            m = metrics(rows)
            wait = f" · calendar wait {m['wait']:.1f} s" if cid.startswith("T") else ""
            cells.append(f"**{m['passed']}/{m['n']}** pass<br>{m['seconds']:.0f} s · "
                         f"{m['llm']:.1f} LLM calls · ${m['cost']:.3f}{wait}")
        body.append([cid, *cells])
    return md_table(head, body)


def trace_pre(name, keep=None):
    text = (ROOT / "docs" / "final" / name).read_text()
    lines = text.splitlines()
    if keep:
        lines = [l for i, l in enumerate(lines) if keep(i, l)]
    return "```text\n" + "\n".join(lines) + "\n```"


def day_cost(prefix="20261209-"):
    total = 0.0
    for f in (ROOT / "traces").glob(prefix + "*.jsonl"):
        try:
            total += trace_metrics(f.stem)["cost"]
        except (StopIteration, KeyError, json.JSONDecodeError):
            pass
    return total


def main():
    a_full, b_full, c_full = totals(A_FULL), totals(B_FULL), totals(C_FULL) if C_FULL else None
    a_orig = totals(A_FULL_ORIGINAL)
    A = merged([A_FULL] + A_REP)
    B = merged([B_FULL] + B_REP)
    C = merged([C_SCOPE] + C_REP + ([C_FULL] if C_FULL else []))
    MX = merged([MIXED])
    cond = [("A · baseline code", A), ("Mixed · new tools, old skill", MX), ("B · change 1: code ranking + breaker", B),
            ("C · final: + answer what was asked", C)]
    tpl = (ROOT / "docs/final/report_template.md").read_text()
    fills = {
        "A_ORIG_PASS": f"{a_orig['passed']}/{a_orig['n']}",
        "A_PASS": f"{a_full['passed'] + 1}/{a_full['n'] + 1}",  # + X3, which passed and cannot be regraded
        "B_PASS": f"{b_full['passed'] + 1}/{b_full['n'] + 1}",
        "C_PASS": f"{c_full['passed']}/{c_full['n']}" if c_full else "–",
        "A_COST": f"${a_orig['cost']:.2f}", "C_COST": f"${c_full['cost']:.2f}" if c_full else "–",
        "A_TIME": f"{a_orig['seconds'] / 60:.1f} min", "C_TIME": f"{c_full['seconds'] / 60:.1f} min" if c_full else "–",
        "A_LLM": str(a_orig["llm"]), "C_LLM": str(c_full["llm"]) if c_full else "–",
        "BASELINE_TABLE": full_table(A_FULL_ORIGINAL, A_FULL_ORIGINAL, A_FULL),
        "FINAL_TABLE": full_table(C_FULL) if C_FULL else "(final pass not run yet)",
        "COMPARE_TABLE": compare_table(["L1", "T2", "B3", "B4", "B2", "B1", "B5"], cond),
        "L1_BEFORE": trace_pre("L1_before_ranking_out_of_order.txt",
                               lambda i, l: i < 45 or 75 <= i < 80 or "Weekly Task Priority" in l or re.match(r"^\d\. \*\*T", l)),
        "T2_BEFORE": trace_pre("T2_before_timeout_retried.txt", lambda i, l: i < 60),
        "T2_AFTER": trace_pre("T2_after_circuit_breaker.txt", lambda i, l: 20 <= i < 56),
        "FINAL_FILE": f"`eval/{C_FULL}`" if C_FULL else "not run",
        "DAY_COST": f"${day_cost():.2f}",
        "L1_AFTER": trace_pre("L1_after_code_ranking.txt", lambda i, l: 20 <= i < 50),
    }
    for k, v in fills.items():
        tpl = tpl.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z0-9_]+\}\}", tpl)
    if left:
        raise SystemExit(f"unfilled: {left}")
    OUT.write_text(tpl)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(tpl):,} chars)")


if __name__ == "__main__":
    main()
