"""Research experiment: do code checks reduce scheduling mistakes? (see docs/checkpoint2/research_plan.md)

    python -m eval.experiment --cases B1 B5 B6 --modes prompt check subagent --repeats 3
    python -m eval.experiment --summarize eval/experiment-<time>.json

Conditions (PLAN_MODE): prompt = skill instructions only; check = main model must validate with
check_plan; subagent = planner subagent behind plan_day. Same cases, data, model and simulated time
in every condition; only PLAN_MODE changes. Every run is saved after it finishes, with its trace ID.

Metrics per run: plan blocks, rule violations (by rule), zero-violation plan, false or wrong shortfall
claims, real shortfalls missed, top-3 order correct, LLM calls, tokens (in, out, thinking), cost, time.
"""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from eval.run_eval import CASES, ROOT, run_case
from tracing.render import PRICE_IN, PRICE_OUT
from tracing.tracer import TRACE_DIR

PLAN_RULES = ("after_deadline", "outside_work_day", "overlaps_event", "unknown_task", "bad_time")


def metrics(record):
    plan = record["details"].get("plan") or {}
    viol = [v for v in plan.get("violations", []) if v["source"] == "answer" or v["source"] == "create_event"]
    by_rule = defaultdict(int)
    for v in viol:
        by_rule[v["rule"]] += 1
    tin = tout = think = calls = 0
    if record.get("trace_id"):
        for line in open(TRACE_DIR / f"{record['trace_id']}.jsonl", encoding="utf-8"):
            s = json.loads(line)
            if s["component"] != "llm":
                continue
            calls += 1
            u = s.get("usage") or {}
            p, c = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
            tin, tout, think = tin + p, tout + c, think + max(0, (u.get("total_tokens") or 0) - p - c)
    checks = record["checks"]
    return {"blocks": len(plan.get("blocks", [])), "violations": len(viol), "violations_by_rule": dict(by_rule),
            "zero_violation_plan": bool(plan.get("blocks")) and not viol,
            "false_shortfall_claims": len(plan.get("shortfall_wrong", [])),
            "missed_real_shortfalls": len(plan.get("shortfall_missing", [])),
            "top3_correct": checks.get("top3 order"), "passed": record["passed"], "llm_calls": calls,
            "tokens_in": tin, "tokens_out": tout, "tokens_thinking": think,
            "cost_usd": round(tin * PRICE_IN + (tout + think) * PRICE_OUT, 4), "duration_s": record["duration_s"]}


def summarize(runs):
    groups = defaultdict(list)
    for r in runs:
        groups[r["plan_mode"]].append(r["metrics"])
    rows = []
    for mode, ms in groups.items():
        n = len(ms)
        blocks = sum(m["blocks"] for m in ms)
        rows.append({"mode": mode, "runs": n,
                     "violation_rate_per_block": round(sum(m["violations"] for m in ms) / blocks, 3) if blocks else None,
                     "zero_violation_plans": f"{sum(m['zero_violation_plan'] for m in ms)}/{n}",
                     "false_shortfall_claims": sum(m["false_shortfall_claims"] for m in ms),
                     "top3_correct": f"{sum(bool(m['top3_correct']) for m in ms)}/{n}",
                     "pass_rate": f"{sum(m['passed'] for m in ms)}/{n}",
                     "mean_llm_calls": round(sum(m["llm_calls"] for m in ms) / n, 1),
                     "mean_cost_usd": round(sum(m["cost_usd"] for m in ms) / n, 4),
                     "mean_duration_s": round(sum(m["duration_s"] for m in ms) / n, 1)})
    return rows


def run(case_ids, modes, repeats):
    out = ROOT / "eval" / f"experiment-{datetime.now():%Y%m%d-%H%M%S}.json"
    cases = [c for c in CASES if c["id"] in case_ids]
    runs = []
    for rep in range(repeats):
        for mode in modes:
            for case in cases:
                os.environ["PLAN_MODE"] = mode
                rec = run_case(case)
                rec["metrics"], rec["repeat"] = metrics(rec), rep + 1
                runs.append(rec)
                m = rec["metrics"]
                print(f"{mode:<8} {case['id']} #{rep + 1}: {m['blocks']} blocks, {m['violations']} violations, "
                      f"{m['false_shortfall_claims']} false shortfalls, ${m['cost_usd']}  [{rec['trace_id']}]", flush=True)
                out.write_text(json.dumps({"cases": case_ids, "modes": modes, "repeats": repeats, "runs": runs,
                                           "summary": summarize(runs)}, indent=2, ensure_ascii=False))
    os.environ.pop("PLAN_MODE", None)
    for row in summarize(runs):
        print(row)
    print(f"Saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--summarize" in a:
        data = json.loads(Path(a[a.index("--summarize") + 1]).read_text())
        for row in summarize(data["runs"]):
            print(row)
        raise SystemExit(0)

    def opt(name, default):
        if name not in a:
            return default
        i = a.index(name) + 1
        vals = []
        while i < len(a) and not a[i].startswith("--"):
            vals.append(a[i])
            i += 1
        return vals
    run(opt("--cases", ["B1", "B5", "B6"]), opt("--modes", ["prompt", "check", "subagent"]),
        int(opt("--repeats", ["3"])[0]))
