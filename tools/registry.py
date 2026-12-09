"""Tool schemas and execution for the daily-briefing agent.

Local tools: load_skill, get_tasks, find_free_slots, get_academic_calendar (real Marist data),
check_plan (code-based plan validator), plan_day (hand-off to the planner subagent).
PLAN_MODE picks what the main model is offered for planning (the research conditions):
  subagent (default)  plan_day          the planner subagent builds and verifies the plan
  check               check_plan        the main model plans and must validate with check_plan
  prompt              neither           the skill's instructions only (the original baseline)
MCP tools (from the calendar MCP server): list_events, create_event.
Every input is validated before a tool runs.
"""
import csv
import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from mcp_integration.client import call_mcp_tool, list_mcp_tools, mcp_tool_names
from skills.loader import load_skill
from tools.plan_check import check_plan
from tools.ranking import rank_tasks

DATA = Path(__file__).resolve().parent.parent / "data"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

LOCAL_TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "load_skill",
        "description": "Load the full instructions of a skill by name. Call this before starting a task that a listed skill covers.",
        "parameters": {"type": "object", "properties": {
            "name": {"type": "string", "description": "Skill name, e.g. daily_briefing"}},
            "required": ["name"]}}},
    {"type": "function", "function": {
        "name": "get_tasks",
        "description": "Return tasks from the task list. Each task has id, title, course, goal_tag, due (YYYY-MM-DDTHH:MM), est_hours, priority (high/medium/low), status. With for_date, code also scores every task on the urgency x importance scale for that briefing day and returns them ranked (rank, urgency, importance, score), with tasks due earlier listed separately: present that order and those scores, do not re-rank.",
        "parameters": {"type": "object", "properties": {
            "status": {"type": "string", "enum": ["open", "done", "any"]},
            "due_on_or_before": {"type": "string", "description": "YYYY-MM-DD; only tasks due on or before this date. Empty string for no limit."},
            "for_date": {"type": "string", "description": "YYYY-MM-DD briefing day to rank the tasks for (the day being planned; the first day of a multi-day plan). Empty string for no ranking."}},
            "required": ["status", "due_on_or_before"]}}},
    {"type": "function", "function": {
        "name": "get_academic_calendar",
        "description": "Look up the real Marist University academic calendar (2026-27, public source) for a date range: holidays, breaks, exam periods, modified schedules and deadlines. Each entry has start, end, type, no_classes and event.",
        "parameters": {"type": "object", "properties": {
            "start_date": {"type": "string", "description": "YYYY-MM-DD"},
            "end_date": {"type": "string", "description": "YYYY-MM-DD (same as start_date for one day)"}},
            "required": ["start_date", "end_date"]}}},
    {"type": "function", "function": {
        "name": "find_free_slots",
        "description": "Find free time on one day inside the user's stored work-day window, excluding all calendar events. Returns slots (start, end, minutes) and total free hours.",
        "parameters": {"type": "object", "properties": {
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "min_minutes": {"type": "integer", "description": "Ignore gaps shorter than this; use 30 if unsure."}},
            "required": ["date", "min_minutes"]}}},
    {"type": "function", "function": {
        "name": "check_plan",
        "description": "Validate a proposed day plan with code before you present it. Checks every block against its task's deadline, the work-day window, calendar events and other blocks, and computes each task's real shortfall (coverage). Fix every violation and call again until ok is true. Report shortfalls only from coverage.",
        "parameters": {"type": "object", "properties": {
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "blocks": {"type": "array", "description": "Work blocks in time order",
                       "items": {"type": "object", "properties": {
                           "task_id": {"type": "string"},
                           "start": {"type": "string", "description": "YYYY-MM-DDTHH:MM"},
                           "end": {"type": "string", "description": "YYYY-MM-DDTHH:MM"}},
                           "required": ["task_id", "start", "end"]}},
            "task_ids": {"type": "array", "items": {"type": "string"},
                         "description": "The ranked tasks the plan is for (so tasks with no block still get a shortfall)."},
            "shortfalls": {"type": "object", "description": "Shortfalls you intend to report, e.g. {\"T01\": 1.25}; checked against the computed ones."}},
            "required": ["date", "blocks"]}}},
    {"type": "function", "function": {
        "name": "plan_day",
        "description": "Hand off day planning to the planner subagent. Give the date and the ranked task IDs (most important first). It returns work blocks that passed the code checks (deadlines, work hours, meetings) and the real shortfall per task. Present its blocks as the day plan.",
        "parameters": {"type": "object", "properties": {
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "task_ids": {"type": "array", "items": {"type": "string"},
                         "description": "Ranked task IDs, most important first (usually your top three)."},
            "avoid": {"type": "array", "description": "Times the plan must not use, e.g. blocks the user declined before (from memory).",
                      "items": {"type": "object", "properties": {"start": {"type": "string", "description": "YYYY-MM-DDTHH:MM"},
                                                                 "end": {"type": "string", "description": "YYYY-MM-DDTHH:MM"}},
                                "required": ["start", "end"]}}},
            "required": ["date", "task_ids"]}}},
]

PLANNING_TOOLS = {"check_plan", "plan_day"}


def plan_mode() -> str:
    mode = os.getenv("PLAN_MODE", "subagent")
    if mode not in ("subagent", "check", "prompt"):
        raise ValueError("PLAN_MODE must be subagent, check or prompt")
    return mode


def offered_local_tools() -> list[dict]:
    keep = {"subagent": {"plan_day"}, "check": {"check_plan"}, "prompt": set()}[plan_mode()]
    return [t for t in LOCAL_TOOL_SCHEMAS if t["function"]["name"] not in PLANNING_TOOLS or t["function"]["name"] in keep]


def get_tool_schemas() -> list[dict]:
    return offered_local_tools() + list_mcp_tools()


def is_mcp_tool(name: str) -> bool:
    return name in mcp_tool_names()


def _date(value, field="date"):
    if not isinstance(value, str) or not DATE_RE.match(value):
        raise ValueError(f"{field} must be YYYY-MM-DD, got {value!r}")
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"{field} {value!r} is not a real calendar date") from None
    return value


def get_tasks(status: str = "open", due_on_or_before: str = "", for_date: str = "", profile: dict | None = None) -> dict:
    if status not in ("open", "done", "any"):
        raise ValueError("status must be open, done or any")
    if due_on_or_before:
        _date(due_on_or_before, "due_on_or_before")
    with open(DATA / "tasks.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if status != "any":
        rows = [r for r in rows if r["status"] == status]
    if due_on_or_before:
        rows = [r for r in rows if r["due"][:10] <= due_on_or_before]
    for r in rows:
        r["est_hours"] = float(r["est_hours"])
        r.pop("is_synthetic", None)
    rows = sorted(rows, key=lambda r: r["due"])
    if not for_date:
        return {"source": "synthetic tasks.csv", "tasks": rows}
    _date(for_date, "for_date")
    return {"source": "synthetic tasks.csv", "ranked_for": for_date,
            "scale": "score = urgency x importance (daily_briefing skill); ties: earlier due first; ranked by code",
            **rank_tasks(rows, for_date, profile or {})}


def get_academic_calendar(start_date: str, end_date: str) -> dict:
    """Entries from the real Marist academic calendar that overlap [start_date, end_date]."""
    _date(start_date, "start_date")
    _date(end_date, "end_date")
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")
    cal = json.loads((DATA / "raw" / "marist_academic_calendar_2026-27.json").read_text(encoding="utf-8"))
    hits = [e for e in cal["entries"] if e["start"] <= end_date and e["end"] >= start_date]
    return {"source": cal["source_url"], "retrieved": cal["retrieved"], "is_synthetic": False,
            "entries": sorted(hits, key=lambda e: e["start"])}


def find_free_slots(date: str, min_minutes: int, profile: dict, mcp_call=call_mcp_tool) -> dict:
    _date(date)
    if not isinstance(min_minutes, int) or not 5 <= min_minutes <= 600:
        raise ValueError("min_minutes must be an integer between 5 and 600")
    prefs = profile.get("preferences", {})
    events = mcp_call("list_events", {"date": date})  # calendar is only read through MCP
    fmt = "%Y-%m-%dT%H:%M"
    day_start = datetime.strptime(f"{date}T{prefs.get('work_day_start', '09:00')}", fmt)
    day_end = datetime.strptime(f"{date}T{prefs.get('work_day_end', '18:00')}", fmt)
    busy = sorted((datetime.strptime(e["start"], fmt), datetime.strptime(e["end"], fmt)) for e in events)
    slots, cursor = [], day_start
    for s, e in busy:
        if e <= cursor:
            continue
        if s > cursor:
            slots.append((cursor, min(s, day_end)))
        cursor = max(cursor, e)
        if cursor >= day_end:
            break
    if cursor < day_end:
        slots.append((cursor, day_end))
    out = [{"start": a.strftime(fmt), "end": b.strftime(fmt), "minutes": int((b - a) / timedelta(minutes=1))}
           for a, b in slots if b > a and (b - a) >= timedelta(minutes=min_minutes)]
    return {"date": date, "work_window": f"{prefs.get('work_day_start')}-{prefs.get('work_day_end')}",
            "slots": out, "total_free_hours": round(sum(s["minutes"] for s in out) / 60, 2)}


def execute_tool(name: str, args: dict[str, Any], profile: dict | None = None, mcp_call=call_mcp_tool, tracer=None) -> Any:
    if name == "load_skill":
        return load_skill(str(args.get("name", "")))
    if name == "get_tasks":
        return get_tasks(args.get("status", "open"), args.get("due_on_or_before", ""), args.get("for_date", ""), profile)
    if name == "get_academic_calendar":
        return get_academic_calendar(args.get("start_date"), args.get("end_date"))
    if name == "find_free_slots":
        return find_free_slots(args.get("date"), args.get("min_minutes", 30), profile or {}, mcp_call)
    if name == "check_plan":
        date = _date(args.get("date"))
        task_ids = args.get("task_ids") or []
        if not isinstance(task_ids, list):
            raise ValueError("task_ids must be a list")
        claims = args.get("shortfalls") if isinstance(args.get("shortfalls"), dict) else None
        slots = find_free_slots(date, 30, profile or {}, mcp_call)["slots"]
        return check_plan(date, args.get("blocks"), get_tasks("open", "")["tasks"],
                          mcp_call("list_events", {"date": date}), profile or {}, task_ids, claims, slots)
    if name == "plan_day":
        from subagents.planner_agent import run_planner
        if tracer is None:
            raise ValueError("plan_day needs a tracer")
        return run_planner(_date(args.get("date")), args.get("task_ids"), profile or {}, tracer, mcp_call,
                           avoid=args.get("avoid") or [], earlier_blocks=args.get("earlier_blocks") or [])
    if is_mcp_tool(name):
        if name == "list_events":
            _date(args.get("date"))
        return mcp_call(name, args)
    raise ValueError(f"Unknown tool: {name}")
