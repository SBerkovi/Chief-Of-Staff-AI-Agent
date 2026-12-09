"""Automatic plan-quality checks for the eval grader.

The plan is read back from the answer (the skill asks for one block per line, "10:00–11:00 T05 ...")
and, when the agent asked to book blocks, from its create_event requests in the trace. Each block is
checked by tools/plan_check.check_plan, the same code the agent's check_plan tool runs.

Shortfall claims ("1.25 h shortfall", "15m shortfall") are compared with the unavoidable shortfall:
the ranked tasks due on the day placed earliest-deadline-first into the free slots, each only before
its own deadline. A claim is correct if it is within 0.25 h of that number; a claim for a task whose
unavoidable shortfall is 0 is wrong (the "T11 0.25 h" error), and a real shortfall must be reported.
"""
import json
import re

from mcp_integration.client import call_mcp_tool
from tools.plan_check import check_plan, edf_shortfalls
from tools.registry import find_free_slots, get_tasks

FMT = "%Y-%m-%dT%H:%M"
TIME_RANGE = re.compile(r"(\d{1,2}):(\d{2})\s*(?:[–—-]|to)\s*(\d{1,2}):(\d{2})")
TASK_ID = re.compile(r"\bT\d{2}\b")
UNIT = r"(h|hr|hrs|hours?|m|min|mins|minutes)\b"
SHORT_BEFORE = re.compile(r"(\d+(?:\.\d+)?)[\s-]*" + UNIT + r"[^\w(]{0,4}shortfall", re.I)  # "1.25 h", "1.25-hour"
SHORT_AFTER = re.compile(r"shortfall(?:\s+of)?[^\d]{0,6}(\d+(?:\.\d+)?)\s*" + UNIT, re.I)
TOLERANCE_H = 0.25


def _plan_section(answer):
    lines = (answer or "").splitlines()
    start = next((i for i, l in enumerate(lines)
                  if re.search(r"plan", l, re.I) and re.match(r"\s*(#|\*\*|\d\.|[A-Z])", l) and not TASK_ID.search(l)), None)
    if start is None:
        return []
    out = []
    for l in lines[start + 1:]:
        if (re.match(r"\s*#", l) or re.match(r"\s*(\*\*)?\s*\d?\.?\s*\**pending", l, re.I)
                or re.match(r"\s*(---|\*\*Waiting for your approval)", l)):  # code-written approval list
            break
        out.append(l)
    return out


def parse_plan_blocks(answer, date):
    """Work blocks written in the answer's plan section: lines with a time range and a task ID."""
    blocks = []
    for l in _plan_section(answer):
        m, t = TIME_RANGE.search(l), TASK_ID.search(l)
        if m and t:
            h1, m1, h2, m2 = m.groups()
            blocks.append({"task_id": t.group(0), "start": f"{date}T{int(h1):02d}:{m1}",
                           "end": f"{date}T{int(h2):02d}:{m2}", "source": "answer"})
    return blocks


def blocks_from_trace(trace_file):
    """create_event requests the model made (queued or not), with the task ID taken from the title."""
    out = []
    for line in open(trace_file, encoding="utf-8"):
        s = json.loads(line)
        if s["component"] != "llm" or not s.get("output"):
            continue
        try:
            o = json.loads(s["output"]) if isinstance(s["output"], str) else s["output"]
        except json.JSONDecodeError:
            continue
        for c in (o or {}).get("tool_calls", []) if isinstance(o, dict) else []:
            if c["name"] != "create_event":
                continue
            try:
                a = json.loads(c.get("arguments") or "{}")
            except json.JSONDecodeError:
                continue
            t = TASK_ID.search(a.get("title", ""))
            out.append({"task_id": t.group(0) if t else None, "start": a.get("start"), "end": a.get("end"),
                        "source": "create_event"})
    return out


def parse_shortfall_claims(answer):
    """[(task_id, hours or None)] for every sentence that reports a shortfall."""
    claims = []
    for line in (answer or "").splitlines():
        if not re.search(r"shortfall|short\b", line, re.I) or re.search(r"no shortfall|shortfalls?:?\s*none", line, re.I):
            continue
        for seg in re.split(r"\.\s+(?=\W{0,3}T\d{2})", line):  # a new sentence that starts with a task ID
            if not re.search(r"shortfall|short\b", seg, re.I):
                continue
            t = TASK_ID.search(seg)
            if not t:
                continue
            m = SHORT_BEFORE.search(seg) or SHORT_AFTER.search(seg)
            hours = None
            if m:
                hours = float(m.group(1)) / (60 if m.group(2).lower().startswith("m") else 1)
            claims.append((t.group(0), hours))
    return claims


def unavoidable_shortfalls(date, task_ids, profile):
    slots = find_free_slots(date, 30, profile)["slots"]
    return edf_shortfalls(date, task_ids, get_tasks("open", "")["tasks"], slots)


def grade_plan(exp, answer, trace_file, profile):
    """Checks for cases with expected.plan_date. Returns ({check name: bool}, details)."""
    date = exp["plan_date"]
    blocks = parse_plan_blocks(answer, date) + blocks_from_trace(trace_file)
    checks, details = {}, {"blocks": blocks}
    if exp.get("plan_required"):
        checks["plan: blocks present"] = bool(blocks)
    if blocks:
        tasks, events = get_tasks("open", "")["tasks"], call_mcp_tool("list_events", {"date": date})
        # A plan line that repeats a block already on the calendar for that task ("14:30–16:00 T05 (already
        # scheduled)") is that event, not a new block, so it is not checked against itself.
        existing = {(e["start"], e["end"], e["title"][:3]) for e in events}
        blocks = [b for b in blocks if (b["start"], b["end"], b["task_id"]) not in existing]
        details["blocks_already_on_calendar_skipped"] = len(details["blocks"]) - len(blocks)
        details["violations"] = []
        for source in ("answer", "create_event"):  # the answer and the booking requests are checked separately
            part = [b for b in blocks if b["source"] == source]
            if part:
                res = check_plan(date, part, tasks, events, profile)
                details["violations"] += [dict(v, source=source) for v in res["violations"]]
        rules = [v["rule"] for v in details["violations"]]
        checks["plan: no block after its deadline"] = "after_deadline" not in rules
        checks["plan: inside work hours"] = "outside_work_day" not in rules
        checks["plan: no meeting overlap"] = "overlaps_event" not in rules
        checks["plan: only real tasks"] = "unknown_task" not in rules and "bad_time" not in rules
    if exp.get("top3_in_order"):
        truth = unavoidable_shortfalls(date, exp["top3_in_order"], profile)
        claims = parse_shortfall_claims(answer)
        details["shortfall_truth"], details["shortfall_claims"] = truth, claims
        wrong = [(t, h) for t, h in claims if t in truth and (truth[t] == 0 or (h is not None and abs(h - truth[t]) > TOLERANCE_H))]
        missing = [t for t, v in truth.items() if v > 0 and t not in {c[0] for c in claims}]
        details["shortfall_wrong"], details["shortfall_missing"] = wrong, missing
        checks["shortfalls: no false or wrong claims"] = not wrong
        if exp.get("plan_required"):  # only when the case asks for a plan (revision 2026-11-30, B3)
            checks["shortfalls: real ones reported"] = not missing
    return checks, details
