"""Compare eval runs before and after a change: pass rate and cost per case, from the saved traces.

    python -m eval.compare --before eval/regrade-A.json eval/regrade-B.json --after eval/results-C.json eval/results-D.json

Each file is a results-*.json or regrade-*.json list. Graded with whatever checks produced the file, so
grade the "before" answers with the current checks first (python -m eval.regrade). Per case: runs passed,
mean wall time, LLM calls (main + subagent), tokens, cost (same prices as tracing.render) and seconds spent
waiting on calendar (MCP) calls. Writes a markdown table to stdout and the numbers to --json if given.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from tracing.render import PRICE_IN, PRICE_OUT
from tracing.tracer import TRACE_DIR


def trace_metrics(trace_id):
    spans = [json.loads(l) for l in open(Path(TRACE_DIR) / f"{trace_id}.jsonl", encoding="utf-8")]
    root = next(s for s in spans if s["parent_id"] is None)
    llm = [s for s in spans if s["component"] == "llm"]
    use = [s.get("usage") or {} for s in llm]
    tin = sum(u.get("prompt_tokens") or 0 for u in use)
    tout = sum(u.get("completion_tokens") or 0 for u in use)
    think = sum(max(0, (u.get("total_tokens") or 0) - (u.get("prompt_tokens") or 0) - (u.get("completion_tokens") or 0))
                for u in use)
    # MCP call spans never nest inside each other (direct calls, or child spans of a local tool), so they add up.
    mcp_wait = sum(s["duration_ms"] for s in spans if s["component"] == "mcp" and s["operation"].startswith("call:"))
    return {"seconds": root["duration_ms"] / 1000, "llm_calls": len(llm), "tokens": tin + tout + think,
            "cost": tin * PRICE_IN + (tout + think) * PRICE_OUT, "mcp_wait_s": mcp_wait / 1000}


def load(files):
    runs = defaultdict(list)
    for f in files:
        for r in json.loads(Path(f).read_text()):
            m = trace_metrics(r["trace_id"]) if r.get("trace_id") else {}
            failed = [k for k, v in r.get("checks", {}).items() if not v]
            runs[r["id"]].append({"passed": r["passed"], "failed": failed, "trace_id": r.get("trace_id"), **m})
    return runs


def mean(rows, key):
    vals = [r[key] for r in rows if key in r]
    return sum(vals) / len(vals) if vals else 0.0


def table(before, after):
    ids = [i for i in dict.fromkeys(list(before) + list(after))]
    out = ["| Case | Before: passed | After: passed | Time s (before → after) | LLM calls | Tokens | Cost $ | Calendar wait s |",
           "|---|---|---|---|---|---|---|---|"]
    for i in ids:
        b, a = before.get(i, []), after.get(i, [])
        cell = lambda k, fmt: f"{fmt.format(mean(b, k))} → {fmt.format(mean(a, k))}"
        out.append(f"| {i} | {sum(r['passed'] for r in b)}/{len(b)} | {sum(r['passed'] for r in a)}/{len(a)} | "
                   f"{cell('seconds', '{:.1f}')} | {cell('llm_calls', '{:.1f}')} | {cell('tokens', '{:,.0f}')} | "
                   f"{cell('cost', '{:.3f}')} | {cell('mcp_wait_s', '{:.1f}')} |")
    return "\n".join(out)


if __name__ == "__main__":
    args = sys.argv[1:]
    bi, ai = args.index("--before"), args.index("--after")
    end = lambda i: next((j for j in range(i + 1, len(args)) if args[j].startswith("--")), len(args))
    before, after = load(args[bi + 1:end(bi)]), load(args[ai + 1:end(ai)])
    print(table(before, after))
    if "--json" in args:
        Path(args[args.index("--json") + 1]).write_text(json.dumps({"before": before, "after": after}, indent=1))
