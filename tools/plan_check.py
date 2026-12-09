"""check_plan: deterministic validator for a proposed day plan (no LLM involved).

A plan is a list of work blocks {task_id, start, end} on one date. Each block is checked against:
  unknown_task      the task ID does not exist (hallucinated)
  bad_time          unparsable time, end <= start, or not on the plan date
  after_deadline    the block ends after the task's due time
  outside_work_day  the block is outside the stored work-day window
  overlaps_event    the block overlaps a calendar event (read through MCP)
  overlaps_block    two blocks overlap each other
Coverage is computed by code, so shortfalls are facts rather than model arithmetic:
  for each task, placed hours before its deadline vs est_hours (only for tasks due on the plan date),
  and the unavoidable shortfall (earliest-deadline-first over the free slots). Two more rules:
  avoidable_shortfall  the plan leaves a shortfall that a better plan would not (time was wasted)
  false_shortfall      a shortfall the planner claims that coverage does not support
"""
import re
from datetime import datetime, timedelta

FMT = "%Y-%m-%dT%H:%M"


def _t(value):
    return datetime.strptime(value, FMT)


TOLERANCE_H = 0.25


def edf_shortfalls(date, task_ids, tasks, slots, booked=None):
    """Unavoidable shortfall per task: tasks due on the date, earliest deadline first, into the free slots,
    each only before its own deadline. Tasks not due on the date get 0."""
    by_id = {t["id"]: t for t in tasks}
    free = [[_t(s["start"]), _t(s["end"])] for s in slots]
    out = {t: 0.0 for t in task_ids}
    for t in sorted((by_id[i] for i in task_ids if i in by_id and by_id[i]["due"][:10] == date), key=lambda t: t["due"]):
        need = timedelta(hours=max(0.0, float(t["est_hours"]) - (booked or {}).get(t["id"], 0.0)))
        due = _t(t["due"])
        for slot in free:
            end = min(slot[1], due)
            if need <= timedelta(0) or end <= slot[0]:
                continue
            take = min(need, end - slot[0])
            slot[0] += take
            need -= take
        out[t["id"]] = round(need.total_seconds() / 3600, 2)
    return out


def check_plan(date: str, blocks: list, tasks: list[dict], events: list[dict], profile: dict,
               focus_task_ids: list | None = None, claimed_shortfalls: dict | None = None,
               free_slots: list | None = None, prior_hours: dict | None = None) -> dict:
    if not isinstance(blocks, list):
        raise ValueError("blocks must be a list of {task_id, start, end}")
    prefs = profile.get("preferences", {})
    day_start = _t(f"{date}T{prefs.get('work_day_start', '09:00')}")
    day_end = _t(f"{date}T{prefs.get('work_day_end', '18:00')}")
    by_id = {t["id"]: t for t in tasks}
    violations, good = [], []

    for i, b in enumerate(blocks):
        label = {"block": i + 1, "task_id": b.get("task_id"), "start": b.get("start"), "end": b.get("end")}
        try:
            s, e = _t(b["start"]), _t(b["end"])
        except (KeyError, TypeError, ValueError):
            violations.append({**label, "rule": "bad_time", "detail": "start/end must be YYYY-MM-DDTHH:MM"})
            continue
        if e <= s or b["start"][:10] != date:
            violations.append({**label, "rule": "bad_time", "detail": f"block must be on {date} and end after it starts"})
            continue
        task = by_id.get(b.get("task_id"))
        if not task:
            violations.append({**label, "rule": "unknown_task", "detail": f"no open task with id {b.get('task_id')!r}"})
            continue
        if task.get("due") and e > _t(task["due"]):  # a task without a due date has no deadline rule
            violations.append({**label, "rule": "after_deadline", "detail": f"{task['id']} is due {task['due']}"})
        if s < day_start or e > day_end:
            violations.append({**label, "rule": "outside_work_day",
                               "detail": f"work day is {prefs.get('work_day_start')}-{prefs.get('work_day_end')}"})
        for ev in events:
            if s < _t(ev["end"]) and _t(ev["start"]) < e:
                violations.append({**label, "rule": "overlaps_event",
                                   "detail": f"{ev['id']} {ev['title']} {ev['start'][11:]}-{ev['end'][11:]}"})
        for j, (gs, ge, gi) in enumerate(good):
            if s < ge and gs < e:
                violations.append({**label, "rule": "overlaps_block", "detail": f"overlaps block {gi}"})
        good.append((s, e, i + 1))

    # Work already on the calendar for a task (an approved block titled "T05: ...") counts as placed.
    booked = {}
    for ev in events:
        m = re.match(r"\s*(T\d{2})\b", ev.get("title", ""))
        if m and m.group(1) in by_id and by_id[m.group(1)].get("due"):
            end = min(_t(ev["end"]), _t(by_id[m.group(1)]["due"]))
            if end > _t(ev["start"]):
                booked[m.group(1)] = booked.get(m.group(1), 0.0) + (end - _t(ev["start"])).total_seconds() / 3600

    for tid, h in (prior_hours or {}).items():  # hours planned for the task on earlier days of the same plan
        booked[tid] = booked.get(tid, 0.0) + float(h)

    coverage = []
    for tid in dict.fromkeys([*(focus_task_ids or []), *(b.get("task_id") for b in blocks)]):
        task = by_id.get(tid)
        if not task or task["due"][:10] != date:
            continue
        due = _t(task["due"])
        placed = 0.0
        for b in blocks:
            if b.get("task_id") != tid:
                continue
            try:
                s, e = _t(b["start"]), min(_t(b["end"]), due)
            except (KeyError, TypeError, ValueError):
                continue
            if e > s:
                placed += (e - s).total_seconds() / 3600
        placed += booked.get(tid, 0.0)
        need = float(task["est_hours"])
        coverage.append({"task_id": tid, "est_hours": need, "placed_before_deadline_hours": round(placed, 2),
                         "already_on_calendar_hours": round(booked.get(tid, 0.0), 2),  # includes earlier days' blocks
                         "shortfall_hours": round(max(0.0, need - placed), 2)})

    if free_slots is not None:
        unavoidable = edf_shortfalls(date, [c["task_id"] for c in coverage], tasks, free_slots, booked)
        for c in coverage:
            c["unavoidable_shortfall_hours"] = unavoidable.get(c["task_id"], 0.0)
            if c["shortfall_hours"] > c["unavoidable_shortfall_hours"] + TOLERANCE_H:
                violations.append({"block": None, "task_id": c["task_id"], "start": None, "end": None,
                                   "rule": "avoidable_shortfall",
                                   "detail": f"plan leaves {c['shortfall_hours']} h short but only "
                                             f"{c['unavoidable_shortfall_hours']} h is unavoidable; use the free time before its deadline"})
    real = {c["task_id"]: c["shortfall_hours"] for c in coverage}
    for tid, hours in (claimed_shortfalls or {}).items():
        try:
            hours = float(hours)
        except (TypeError, ValueError):
            hours = None
        if hours and (tid not in real or hours is None or abs(hours - real[tid]) > TOLERANCE_H):
            violations.append({"block": None, "task_id": tid, "start": None, "end": None, "rule": "false_shortfall",
                               "detail": f"claimed {hours} h, computed {real.get(tid, 0.0)} h"})

    return {"date": date, "ok": not violations, "n_blocks": len(blocks), "violations": violations,
            "coverage": coverage,
            "note": "Computed by code. Fix every violation; report only shortfalls listed in coverage."}
