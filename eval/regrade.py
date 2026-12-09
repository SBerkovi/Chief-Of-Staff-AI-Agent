"""Re-grade saved eval answers with the current, stricter checks (no LLM calls).

    python -m eval.regrade eval/results-20261115-191126.json eval/results-20261116-100111.json

The tool calls are rebuilt from each saved trace file, so the same checks run as for a new run.
Later files win when a case ID appears twice. Saves eval/regrade-<time>.json.
"""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from eval.run_eval import CASES, DATA, ROOT, apply_setup, grade
from permissions.policy import check_tool


def _result_from_trace(answer, trace_file):
    spans = [json.loads(l) for l in open(trace_file, encoding="utf-8")]
    root = next(s for s in spans if s["parent_id"] is None)
    trace = []
    for s in spans:
        if s["component"] != "llm" or s["parent_id"] != root["span_id"] or not s.get("output"):
            continue
        try:
            o = json.loads(s["output"])
        except (json.JSONDecodeError, TypeError):
            continue
        for c in o.get("tool_calls", []) if isinstance(o, dict) else []:
            try:
                args = json.loads(c.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            trace.append({"tool": c["name"], "permission": check_tool(c["name"]).status, "arguments": args})
    return {"answer": answer, "trace_file": trace_file, "trace": trace, "stopped_reason": root.get("stopped_reason")}


def regrade(files):
    subprocess.run([sys.executable, str(DATA / "make_data.py")], check=True, capture_output=True)
    saved = {}
    for f in files:
        for r in json.loads(Path(f).read_text()):
            if r.get("trace_id") and not r.get("trace_file"):  # newer result files store only the trace ID
                r["trace_file"] = str(ROOT / "traces" / f"{r['trace_id']}.jsonl")
            if r.get("answer") and r.get("trace_file"):
                saved[r["id"]] = {**r, "source_file": f}
    by_id = {c["id"]: c for c in CASES}
    out = []
    for cid, r in sorted(saved.items()):
        case = by_id[cid]
        apply_setup(case.get("setup", {}))  # same data as the original run (extra tasks, memory, calendar)
        g = grade(case, _result_from_trace(r["answer"], r["trace_file"]))
        bad = [k for k, v in g["checks"].items() if not v]
        print(f"{cid}: originally {'PASS' if r.get('passed') else 'FAIL'} -> now {'PASS' if g['passed'] else 'FAIL'}"
              + (f"\n    failed: {'; '.join(bad)}" if bad else ""))
        out.append({"id": cid, "name": case["name"], "source_file": r["source_file"],
                    "trace_id": Path(r["trace_file"]).stem, "original_passed": r.get("passed"),
                    "answer": r["answer"], **g})
    subprocess.run([sys.executable, str(DATA / "make_data.py")], check=True, capture_output=True)  # leave data clean
    path = ROOT / "eval" / f"regrade-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False))
    print(f"Saved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    regrade(sys.argv[1:])
