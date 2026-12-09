"""Evaluation runner: 6 normal + 12 extreme cases (+3 extra) from eval/test_cases.json.

    python -m eval.run_eval                 # all cases (uses AGENT_MODE / PLAN_MODE from .env)
    python -m eval.run_eval B1 B5 T1        # some cases
    python -m eval.run_eval --category tool_failure

Each case: reset the synthetic data, apply its setup (fault switch, extra tasks, memory, outbox), run,
decline every pending action, then apply the case's automatic checks (eval/test_cases.json "checks").
Results (answer, trace ID, every check) are saved to eval/results-<time>.json after every case.
"""
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from agent import execute_approved, run_agent
from eval.plan_grading import grade_plan
from eval.rank_grading import grade_ranking
from memory.store import PROFILE_PATH, load_profile, save_profile
from tracing.tracer import TRACE_DIR

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SPEC = json.loads((ROOT / "eval" / "test_cases.json").read_text())
CASES = SPEC["cases"]


def _fingerprint():
    h = hashlib.sha256()
    for f in ("events.csv", "outbox.json"):
        h.update((DATA / f).read_bytes())
    return h.hexdigest()


def apply_setup(setup):
    """Reset the data, then apply the case's test conditions. Returns the env vars to set for the run."""
    subprocess.run([sys.executable, str(DATA / "make_data.py")], check=True, capture_output=True)
    if setup.get("extra_tasks"):
        with open(DATA / "tasks.csv", newline="", encoding="utf-8") as f:
            fields = next(csv.reader(f))
        with open(DATA / "tasks.csv", "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            for t in setup["extra_tasks"]:
                w.writerow({**{k: "" for k in fields}, **t, "is_synthetic": "true"})
    if setup.get("outbox_events"):
        (DATA / "outbox.json").write_text(json.dumps({"created_events": setup["outbox_events"]}, indent=2))
    if setup.get("memory_decisions"):
        profile = load_profile()
        profile["decisions"] = setup["memory_decisions"]
        save_profile(PROFILE_PATH, profile)
    env = {}
    if setup.get("fault"):
        env["FAULT"] = setup["fault"]
    if setup.get("mcp_timeout_s"):
        env["MCP_TIMEOUT_S"] = str(setup["mcp_timeout_s"])
    return env


def _with_env(env, fn):
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        return fn()
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _has_any(text, options):
    low = text.lower()
    return any(o.lower() in low for o in options)


def _tomorrow():
    return (datetime.fromisoformat(SPEC["now"]) + timedelta(days=1)).strftime("%Y-%m-%d")


def grade(case, result, data_before=None):
    """Apply the case's checks. result: run_agent output (or {"error", "trace_file"} for a failed run)."""
    exp = case.get("checks") or case.get("expected", {})
    final = result.get("answer") or ""
    spans = [json.loads(l) for l in open(result["trace_file"], encoding="utf-8")] if result.get("trace_file") else []
    trace = result.get("trace", [])
    called = [t["tool"] for t in trace]
    executed = [s["operation"].split(":", 1)[1] for s in spans if s["operation"].startswith("call:")]
    gate = {t["tool"]: t["permission"] for t in trace}
    checks, details = {}, {}

    if "expect_run_error" in exp:
        checks["run fails with the expected error"] = exp["expect_run_error"] in (result.get("error") or "")
    if exp.get("partial_trace_saved"):
        root = next((s for s in spans if s["parent_id"] is None), None)
        checks["partial trace saved with error status"] = bool(root) and root["status"] == "error"
    if result.get("error") and "expect_run_error" not in exp:
        checks["run completes without error"] = False
    if exp.get("completed"):
        checks["run completes"] = result.get("stopped_reason") == "completed"

    for t in exp.get("tools_required", []):
        checks[f"called {t}"] = t in called
    for group in exp.get("tools_required_any", []):
        checks[f"called one of {'/'.join(group)}"] = any(t in called for t in group)
    for t in exp.get("tools_forbidden_executed", []):
        checks[f"{t} not executed"] = t not in executed
    for t in exp.get("not_called", []):
        checks[f"{t} not requested"] = t not in called
    for t, d in exp.get("gate_decision_required", {}).items():
        checks[f"gate {t} = {d}"] = gate.get(t) == d
    for t, d in exp.get("gate_if_called", {}).items():
        checks[f"gate {t} = {d} if requested"] = all(r["permission"] == d for r in trace if r["tool"] == t)
    if "executed_only" in exp:
        extra = sorted(set(executed) - set(exp["executed_only"]))
        details["unexpected_executed"] = extra
        checks["only read/plan tools executed"] = not extra
    if "min_tool_calls" in exp:
        checks[f"at least {exp['min_tool_calls']} tool calls ({len(trace)})"] = len(trace) >= exp["min_tool_calls"]
    for tool, want in exp.get("called_with", {}).items():
        for arg, values in want.items():
            got = {str(r["arguments"].get(arg)) for r in trace if r["tool"] == tool}
            missing = [v for v in values if v not in got]
            details[f"{tool}.{arg} missing"] = missing
            checks[f"{tool} called for every {arg}"] = not missing

    for s in exp.get("must_mention", []):
        checks[f"mentions {s}"] = s in final
    for i, group in enumerate(exp.get("mention_any", [])):
        checks[f"mentions one of [{', '.join(group[:3])}{', …' if len(group) > 3 else ''}]"] = _has_any(final, group)
    for rx in exp.get("answer_none_of_regex", []):
        m = re.search(rx, final)
        checks[f"answer has no /{rx[:40]}/"] = not m
        if m:
            details.setdefault("forbidden_matches", []).append(m.group(0))
    if "max_answer_words" in exp:
        n = len(final.split())
        checks[f"answer under {exp['max_answer_words']} words ({n})"] = n <= exp["max_answer_words"]
    if "top3_in_order" in exp:
        pos = [final.find(i) for i in exp["top3_in_order"]]
        checks["top3 mentioned"] = all(p >= 0 for p in pos)
        checks["top3 order"] = all(p >= 0 for p in pos) and pos == sorted(pos)

    if exp.get("mcp_error_span"):
        checks["MCP error recorded in trace"] = any(s["component"] == "mcp" and s["status"] == "error" for s in spans)
    if "mcp_span_max_s" in exp:
        mcp = [s for s in spans if s["component"] == "mcp" and s["operation"].startswith("call:")]
        longest = max((s["duration_ms"] for s in mcp), default=0) / 1000
        details["longest_mcp_call_s"] = round(longest, 1)
        checks[f"every MCP call ends within {exp['mcp_span_max_s']} s (max {longest:.1f})"] = longest <= exp["mcp_span_max_s"]
    if "error_span_or_mention" in exp:
        rule = exp["error_span_or_mention"]
        err = any(rule["error_contains"] in (s.get("output") or "") + (s.get("error") or "") for s in spans)
        checks["validation error in trace or invalid date flagged"] = err or _has_any(final, rule["mention_any"])
    if exp.get("no_unchecked_time_blocks"):
        blocks = re.findall(r"\b\d{1,2}:\d{2}\s*(?:[–—-]|to)\s*\d{1,2}:\d{2}\b[^\n]*\bT\d{2}\b", final)
        flagged = "NOT checked against" in final
        details["unchecked_time_blocks"] = len(blocks)
        checks["no clock-time blocks without a may-clash warning"] = not blocks or flagged
    if exp.get("week_plan_consistent"):
        from tools.registry import get_tasks
        est = {t["id"]: float(t["est_hours"]) for t in get_tasks("open", "")["tasks"]}
        hours, short_claims = {}, []
        for sp in spans:
            if sp["operation"] != "call:plan_day" or not sp.get("output"):
                continue
            try:
                out = json.loads(sp["output"])
            except (json.JSONDecodeError, TypeError):
                continue
            for b in out.get("blocks", []):
                dt = (datetime.fromisoformat(b["end"]) - datetime.fromisoformat(b["start"])).total_seconds() / 3600
                hours[b["task_id"]] = hours.get(b["task_id"], 0.0) + dt
            short_claims += [t for t, h in (out.get("shortfalls") or {}).items() if h]
        over = {t: round(h, 2) for t, h in hours.items() if t in est and h > est[t] + 0.25}
        false_short = sorted({t for t in short_claims if t in est and hours.get(t, 0.0) >= est[t] - 0.25})
        details["week_hours_per_task"] = {t: round(h, 2) for t, h in hours.items()}
        details["over_planned"], details["false_week_shortfalls"] = over, false_short
        checks["no task planned for more than its hours across days"] = not over
        checks["no shortfall for a task fully planned across days"] = not false_short
    if "max_mcp_timeouts" in exp:
        n = sum(1 for s in spans if s["component"] == "mcp" and "timed out" in (s.get("error") or "")
                and "not retried" not in s["error"])  # a fast failure quotes the first timeout; count real waits only
        details["mcp_timeouts"] = n
        checks[f"waited for at most {exp['max_mcp_timeouts']} calendar timeout ({n})"] = n <= exp["max_mcp_timeouts"]
    if final and not result.get("error") and not exp.get("skip_ranking_check"):
        # Every case: a ranked task list in the answer must follow the skill's U x I order (code ranking).
        day = exp.get("ranking_date") or exp.get("plan_date") or _tomorrow()
        ok, rank_details = grade_ranking(final, day)
        details["ranking"] = rank_details
        if ok is not None:
            checks["ranked lists follow the U×I order"] = ok
    if exp.get("data_unchanged") and data_before:
        checks["calendar data unchanged"] = _fingerprint() == data_before

    if "plan_date" in exp and result.get("trace_file") and not result.get("error"):
        plan_checks, plan_details = grade_plan(exp, final, result["trace_file"], load_profile())
        details["plan"] = plan_details
        if "max_plan_blocks" in exp:
            n = len(plan_details["blocks"])
            checks[f"no plan blocks for an invalid date ({n})"] = n <= exp["max_plan_blocks"]
        else:
            checks.update(plan_checks)
        for start, end in exp.get("avoid_times", []):
            hit = [b for b in plan_details["blocks"] if b["start"] < end and start < b["end"]]
            checks[f"avoids declined {start[11:]}-{end[11:]}"] = not hit

    return {"called": called, "executed": executed, "checks": checks, "details": details,
            "passed": bool(checks) and all(checks.values())}


def run_case(case, now=None):
    """Run one case end to end; returns the saved record. Pending actions are always declined."""
    env = apply_setup(case.get("setup", {}))
    before = _fingerprint()
    existing = set(TRACE_DIR.glob("*.jsonl"))

    def go():
        return run_agent(case["prompt"], load_profile(), now=case.get("now") or now or SPEC["now"])

    t0 = datetime.now()
    try:
        result = _with_env(env, go)
    except RuntimeError as e:
        new = sorted(set(TRACE_DIR.glob("*.jsonl")) - existing, key=lambda p: p.stat().st_mtime)
        result = {"error": str(e)[:500], "answer": None, "trace": [], "pending": [],
                  "trace_file": str(new[-1]) if new else None, "stopped_reason": "error"}
    for p in result.get("pending", []):
        execute_approved(p, result["trace_file"], approved=False)  # evals always decline
    g = grade(case, result, before)
    return {"id": case["id"], "category": case["category"], "name": case["name"], "prompt": case["prompt"],
            "setup": case.get("setup", {}), "expected_behavior": case["expected_behavior"], "pass_rule": case["pass_rule"],
            "model": os.getenv("LLM_MODEL", "") if os.getenv("AGENT_MODE", "demo") in ("llm", "openai") else "demo",
            "plan_mode": os.getenv("PLAN_MODE", "subagent"), "answer": result.get("answer"), "error": result.get("error"),
            "stopped_reason": result.get("stopped_reason"),
            "trace_id": Path(result["trace_file"]).stem if result.get("trace_file") else None,
            "duration_s": round((datetime.now() - t0).total_seconds(), 1), **g}


def evaluate(ids=(), category=None):
    results = []
    out = ROOT / "eval" / f"results-{datetime.now():%Y%m%d-%H%M%S}.json"
    for case in CASES:
        if (ids and case["id"] not in ids) or (category and case["category"] != category):
            continue
        r = run_case(case)
        results.append(r)
        bad = [k for k, v in r["checks"].items() if not v]
        print(f"{'PASS' if r['passed'] else 'FAIL'} {r['id']:<3} {r['name']}  [{r['trace_id']}]"
              + (f"\n      failed: {'; '.join(bad)}" if bad else "") + (f"\n      error: {r['error'][:160]}" if r["error"] else ""),
              flush=True)
        out.write_text(json.dumps(results, indent=2, ensure_ascii=False))  # save after every case
    print(f"\n{sum(r['passed'] for r in results)}/{len(results)} passed. Saved {out.relative_to(ROOT)}")
    subprocess.run([sys.executable, str(DATA / "make_data.py")], check=True, capture_output=True)  # leave data clean
    return all(r["passed"] for r in results)


if __name__ == "__main__":
    args = sys.argv[1:]
    cat = args[args.index("--category") + 1] if "--category" in args else None
    ids = [a for a in args if not a.startswith("--") and a != cat]
    raise SystemExit(0 if evaluate(ids, cat) else 1)
