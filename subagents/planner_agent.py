"""Planner subagent: turns the ranked tasks into a day plan that passes check_plan.

The main agent hands off through the plan_day tool (date + task IDs in priority order). The subagent is a
separate model call with its own system prompt, its own bounded loop, and only two tools:
find_free_slots and check_plan. It cannot read other data or write the calendar.

check_plan is plain code (tools/plan_check.py). The subagent must fix every violation before it hands
the plan back. Code then re-checks the final plan (the "guard"):
  * blocks that still break a rule are removed;
  * if the plan still wastes time (avoidable shortfall) or the subagent produced no valid plan,
    the deterministic earliest-deadline-first plan is used instead, and the result says so.
So the main agent never receives a plan with known violations, and the trace shows whether the
model's own plan passed (outcome "model_plan_ok") or needed the guard.

In demo mode (AGENT_MODE=demo) the deterministic plan is used directly, so tests stay offline.
Every step is traced under the plan_day span: handoff, the subagent's LLM calls, its tool calls
(with permission checks), and the final verification.
"""
import json
import os
import re
from datetime import timedelta

from permissions.policy import check_tool
from tools.plan_check import FMT, _t

SUBAGENT_TOOLS = {"find_free_slots", "check_plan"}

PLANNER_PROMPT = """You are a scheduling subagent. You receive one date, the user's work-day window, the day's
calendar events, and tasks in priority order, each with a due time and est_hours.

Produce work blocks for the tasks:
1. Call find_free_slots for the date (min_minutes 30). Place blocks only inside the returned slots.
2. A block for a task must end at or before that task's due time. Never use time after a deadline for that task.
3. Tasks due on the date: earliest deadline first, as many hours as fit, split across slots if needed.
   Tasks due later: use remaining free time.
4. Call check_plan with your blocks (and the shortfalls you would report). If it returns violations,
   fix them and call check_plan again.
5. When check_plan returns ok, reply with ONLY this JSON, no prose:
{"blocks": [{"task_id": "T01", "start": "YYYY-MM-DDTHH:MM", "end": "YYYY-MM-DDTHH:MM"}], "shortfalls": {"T01": 1.25}, "notes": "one sentence"}
Shortfalls must equal check_plan's coverage; list only tasks with a shortfall above 0."""

SUBAGENT_SCHEMAS = [
    {"type": "function", "function": {
        "name": "find_free_slots",
        "description": "Free time on the date inside the work-day window, excluding calendar events.",
        "parameters": {"type": "object", "properties": {
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "min_minutes": {"type": "integer"}}, "required": ["date", "min_minutes"]}}},
    {"type": "function", "function": {
        "name": "check_plan",
        "description": "Validate blocks with code: deadline, work-day window, overlaps with events and other blocks, unknown tasks, avoidable and false shortfalls. Returns ok, violations and coverage (computed shortfall per task).",
        "parameters": {"type": "object", "properties": {
            "blocks": {"type": "array", "items": {"type": "object", "properties": {
                "task_id": {"type": "string"}, "start": {"type": "string"}, "end": {"type": "string"}},
                "required": ["task_id", "start", "end"]}},
            "shortfalls": {"type": "object", "description": "Shortfalls you would report, e.g. {\"T01\": 1.25}"}},
            "required": ["blocks"]}}},
]


def _parse_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def edf_plan(date, tasks, slots):
    """Deterministic plan: earliest deadline first into the free slots, each task only before its deadline."""
    free = [[_t(s["start"]), _t(s["end"])] for s in slots]
    blocks = []
    for t in sorted(tasks, key=lambda t: t.get("due") or "9999"):
        need = timedelta(hours=float(t["est_hours"]))
        due = _t(t["due"]) if t.get("due") else None  # no due date: any free time
        for slot in free:
            end = min(slot[1], due) if due else slot[1]
            if need <= timedelta(0) or end - slot[0] < timedelta(minutes=15):
                continue
            take = min(need, end - slot[0])
            blocks.append({"task_id": t["id"], "start": slot[0].strftime(FMT), "end": (slot[0] + take).strftime(FMT)})
            slot[0] += take
            need -= take
    return sorted(blocks, key=lambda b: b["start"])


def subtract(slots, busy):
    """Remove busy intervals (e.g. declined times) from free slots; drop pieces under 15 minutes."""
    out = []
    for s in slots:
        pieces = [[_t(s["start"]), _t(s["end"])]]
        for b in busy:
            bs, be = _t(b["start"]), _t(b["end"])
            nxt = []
            for a, z in pieces:
                if be <= a or bs >= z:
                    nxt.append([a, z])
                    continue
                if bs > a:
                    nxt.append([a, bs])
                if be < z:
                    nxt.append([be, z])
            pieces = nxt
        out += [{"start": a.strftime(FMT), "end": z.strftime(FMT), "minutes": int((z - a).total_seconds() // 60)}
                for a, z in pieces if z - a >= timedelta(minutes=15)]
    return out


def run_planner(date, task_ids, profile, tracer, mcp_call, model=None, max_steps=None, avoid=(), earlier_blocks=()):
    from llm_client import get_model
    from tools.plan_check import check_plan
    from tools.registry import _date, find_free_slots, get_tasks

    _date(date)
    if not isinstance(task_ids, list) or not task_ids or not all(isinstance(t, str) for t in task_ids):
        raise ValueError("task_ids must be a non-empty list of task IDs in priority order")
    all_open = get_tasks("open", "")["tasks"]
    by_id = {t["id"]: t for t in all_open}
    unknown = [t for t in task_ids if t not in by_id]
    tasks = [by_id[t] for t in task_ids if t in by_id]
    if not tasks:
        return {"date": date, "blocks": [], "unknown_task_ids": unknown,
                "error": "none of these task IDs exist as open tasks; nothing to plan"}
    if not isinstance(avoid, list) or not all(isinstance(a, dict) and "start" in a and "end" in a for a in avoid):
        raise ValueError("avoid must be a list of {start, end}")
    for a in avoid:
        _t(a["start"]), _t(a["end"])  # validates the format
    avoid_events = [{"id": "AVOID", "title": "time the user declined", "start": a["start"], "end": a["end"]} for a in avoid]
    events = mcp_call("list_events", {"date": date}) + avoid_events  # avoided times count as busy in every check
    slots = subtract(find_free_slots(date, 30, profile, mcp_call)["slots"], avoid)
    model = model or get_model()
    is_demo = getattr(model, "name", "") == "demo"
    max_steps = max_steps or int(os.getenv("PLANNER_MAX_STEPS", "6"))

    # Hours already planned for each task on earlier days of the same request (passed in by code, not the model).
    prior = {}
    for b in earlier_blocks or []:
        try:
            if b["start"][:10] < date:
                prior[b["task_id"]] = prior.get(b["task_id"], 0.0) + (_t(b["end"]) - _t(b["start"])).total_seconds() / 3600
        except (KeyError, TypeError, ValueError):
            continue

    def check(blocks, claims=None):
        return check_plan(date, blocks, all_open, events, profile, [t["id"] for t in tasks], claims, slots, prior)

    def run_tool(name, args):
        with tracer.span("permission", "check", input={"tool": name, "agent": "planner"}) as sp:
            decision = check_tool(name)
            sp["output"] = decision.status
        if name not in SUBAGENT_TOOLS or decision.status != "allowed":
            return {"error": f"{name} is not available to the planner subagent"}
        with tracer.span("tool", f"call:{name}", input=args, agent="planner") as sp:
            try:
                if name == "find_free_slots":
                    out = find_free_slots(args.get("date", date), args.get("min_minutes", 30), profile, mcp_call)
                    if avoid:
                        before = out["total_free_hours"]
                        out["slots"] = subtract(out["slots"], avoid)
                        # Recompute the total from the slots actually returned, so the number matches the list.
                        out["total_free_hours"] = round(sum(s["minutes"] for s in out["slots"]) / 60, 2)
                        out["free_hours_before_declined_times_removed"] = before
                        out["note"] = "times the user declined are already removed"
                else:
                    out = check(args.get("blocks"), args.get("shortfalls"))
            except (ValueError, TypeError, KeyError) as e:
                sp["status"], out = "error", {"error": str(e)}
            sp["output"] = out
        return out

    # Hours still needed = estimate - (approved blocks on the calendar + blocks planned on earlier days).
    # check([]) reports both for tasks due on this date; for tasks due later only the earlier-day hours apply.
    booked_cov = {c["task_id"]: c.get("already_on_calendar_hours", 0.0)
                  for c in check([])["coverage"]}  # e.g. an approved "T05: ..." block
    done = {t["id"]: booked_cov.get(t["id"], prior.get(t["id"], 0.0)) for t in tasks}
    tasks = [dict(t, est_hours=round(max(0.0, float(t["est_hours"]) - done[t["id"]]), 2)) for t in tasks]
    tasks = [t for t in tasks if t["est_hours"] > 0] or tasks[:0]
    if not tasks:
        return {"date": date, "blocks": [], "shortfalls": {}, "verified": True, "outcome": "nothing_left_to_plan",
                "planner_llm_calls": 0, "coverage": [], "removed_by_guard": [], "unknown_task_ids": unknown,
                "notes": "these tasks are already fully planned on earlier days or on the calendar",
                "instructions": "Say these tasks are already covered; there is nothing new to plan for them on this date."}
    brief = {"date": date, "work_day": {k: profile.get("preferences", {}).get(k) for k in ("work_day_start", "work_day_end")},
             "events": [{k: e[k] for k in ("id", "title", "start", "end")} for e in events],
             "avoid_times_user_declined": avoid,
             "hours_planned_on_earlier_days": {k: round(v, 2) for k, v in prior.items()},
             "tasks_in_priority_order": [{k: t[k] for k in ("id", "title", "due", "est_hours")} for t in tasks],
             "note": "est_hours is what is still needed; hours already on the calendar are subtracted"}
    with tracer.span("subagent", "handoff", input=brief, agent="planner") as sp:
        sp["output"] = "demo planner (deterministic)" if is_demo else "planner subagent started"

    blocks, claims, notes, llm_calls = None, {}, "", 0
    if is_demo:
        blocks, notes = edf_plan(date, tasks, slots), "demo planner (deterministic, not an LLM)"
    else:
        messages = [{"role": "system", "content": PLANNER_PROMPT}, {"role": "user", "content": json.dumps(brief)}]
        for step in range(max_steps):
            with tracer.span("llm", "complete", input={"agent": "planner", "step": step + 1}, agent="planner") as sp:
                reply = model.complete(messages, SUBAGENT_SCHEMAS)
                calls = reply.get("tool_calls") or []
                sp["output"] = {"text": reply.get("content"),
                                "tool_calls": [{"name": c["function"]["name"], "arguments": c["function"].get("arguments")} for c in calls]}
                sp["usage"] = reply.get("_usage")
                if reply.get("_retries"):
                    sp["rate_limit_retries"] = reply["_retries"]
            llm_calls += 1
            if not calls:
                parsed = _parse_json(reply.get("content"))
                if parsed and isinstance(parsed.get("blocks"), list):
                    blocks, claims, notes = parsed["blocks"], parsed.get("shortfalls") or {}, parsed.get("notes", "")
                break
            messages.append({"role": "assistant", "content": reply.get("content"), "tool_calls": calls})
            for c in calls:
                try:
                    args = json.loads(c["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                out = run_tool(c["function"]["name"], args if isinstance(args, dict) else {})
                messages.append({"role": "tool", "tool_call_id": c["id"], "name": c["function"]["name"],
                                 "content": json.dumps(out, default=str)})

    # Guard: code re-checks the plan the subagent handed back.
    with tracer.span("subagent", "verify_plan", input={"blocks": blocks, "claimed_shortfalls": claims}, agent="planner") as sp:
        removed, outcome = [], "demo_plan" if is_demo else "model_plan_ok"
        if blocks is None:
            outcome, blocks = "no_valid_plan_used_fallback", edf_plan(date, tasks, slots)
        result = check(blocks, claims)
        if not result["ok"] and outcome == "model_plan_ok":
            bad = {v["block"] for v in result["violations"] if v["block"]}
            removed = [dict(b, rules=[v["rule"] for v in result["violations"] if v["block"] == i + 1])
                       for i, b in enumerate(blocks) if i + 1 in bad]
            blocks = [b for i, b in enumerate(blocks) if i + 1 not in bad]
            outcome = "guard_removed_blocks"
            result = check(blocks)
            if not result["ok"]:  # still wasting time: use the deterministic plan
                outcome, blocks = "guard_used_fallback", edf_plan(date, tasks, slots)
                result = check(blocks)
        sp["output"] = {"outcome": outcome, "ok": result["ok"], "removed_by_guard": removed,
                        "violations_left": result["violations"]}

    return {"date": date, "planner": "demo" if is_demo else "llm", "planner_llm_calls": llm_calls,
            "outcome": outcome, "verified": result["ok"], "blocks": blocks,
            "shortfalls": {c["task_id"]: c["shortfall_hours"] for c in result["coverage"] if c["shortfall_hours"]},
            "coverage": result["coverage"], "removed_by_guard": removed, "unknown_task_ids": unknown, "notes": notes,
            "instructions": "Present exactly these blocks as the day plan, one per line as 'HH:MM–HH:MM T01 title'. "
                            "Report only these shortfalls. To book them, call create_event once per block "
                            "(it needs the user's approval)."}
