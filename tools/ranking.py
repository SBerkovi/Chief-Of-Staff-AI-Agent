"""Urgency x importance ranking, computed by code (the daily_briefing skill's scale).

Before this, the model scored and sorted tasks itself. It usually got it right, but in the
2026-12-09 baseline the L1 week summary broke the tie rule twice (T01 before T05, T02 before T11).
get_tasks(for_date=...) now returns the scores and the order from this module, and the skill tells
the model to present them as given.

Scale (skills/daily_briefing/SKILL.md, section 2):
  Urgency U from the due date relative to the briefing day D:
    on D 5 · D+1 4 · D+2..D+3 3 · D+4..D+7 2 · later 1
  Importance I = priority base (high 3, medium 2, low 1) + the goal bonus stored in memory for the
    task's goal_tag, capped at 5.
  Score = U x I; ties go to the earlier due datetime.
Only tasks due on or after D are ranked; earlier ones are returned as due_before_this_day.
Tasks with no due date are returned as no_due_date (not ranked: the scale has no urgency for them).
"""
from datetime import date as Date

PRIORITY_BASE = {"high": 3, "medium": 2, "low": 1}


def urgency(due: str, day: str) -> int:
    days = (Date.fromisoformat(due[:10]) - Date.fromisoformat(day)).days
    if days <= 0:
        return 5
    if days == 1:
        return 4
    if days <= 3:
        return 3
    if days <= 7:
        return 2
    return 1


def goal_bonuses(profile: dict) -> dict:
    return {g.get("tag"): int(g.get("importance_bonus", 0)) for g in (profile or {}).get("goals", []) if g.get("tag")}


def importance(task: dict, bonuses: dict) -> int:
    return min(5, PRIORITY_BASE.get(task.get("priority", ""), 1) + bonuses.get(task.get("goal_tag"), 0))


def rank_tasks(tasks: list[dict], day: str, profile: dict) -> dict:
    """Return {"ranked": [...], "due_before_this_day": [...], "no_due_date": [...]} for briefing day `day`."""
    bonuses = goal_bonuses(profile)
    ranked, before, undated = [], [], []
    for t in tasks:
        if not t.get("due"):
            undated.append(t)
        elif t["due"][:10] < day:
            before.append(t)
        else:
            u, i = urgency(t["due"], day), importance(t, bonuses)
            ranked.append({**t, "urgency": u, "importance": i, "score": u * i})
    ranked.sort(key=lambda t: (-t["score"], t["due"]))
    for n, t in enumerate(ranked, 1):
        t["rank"] = n
    return {"ranked": ranked, "due_before_this_day": before, "no_due_date": undated}
