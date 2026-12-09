"""Automatic check: every ranked task list in the answer follows the urgency x importance order.

Added after the 2026-12-09 baseline, where all 21 cases passed but the L1 week summary listed
T01 before T05 (both 20; T05 is due earlier) and T02 before T11 (both 15; T11 is due earlier).
The top-3 checks only covered B-cases, so nothing caught it.

A ranked section is a heading (markdown "#" or a bold-only line) that mentions top / priorit / rank,
up to the next heading. The task IDs in it, in order of first mention, must appear in the order the
code ranking (tools/ranking.py, the skill's scale) gives for that section's day: the day named in the
nearest heading above it, or the briefing day for a week summary. IDs the ranking does not cover
(no due date, due before the day) are ignored.
"""
import re

from memory.store import load_profile
from tools.ranking import rank_tasks
from tools.registry import get_tasks

HEADING = re.compile(r"^\s*(#{1,6}\s+.*|\*\*[^*\n]+\*\*:?\s*)$")
RANKED_HEADING = re.compile(r"top|priorit|rank", re.I)
TASK_ID = re.compile(r"\bT\d{2}\b")
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
DAY_IN_HEADING = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+(\d{1,2})\b", re.I)


def ranked_sections(answer, default_day):
    """[(day, [task IDs in order of first mention])] for each ranked section.

    A section is ranked for the day named in the nearest heading above it (multi-day answers rank each day
    for itself), except a heading that says "week", which is ranked for default_day (the first day)."""
    sections, current, day = [], None, default_day
    for line in (answer or "").splitlines():
        if HEADING.match(line):
            m = DAY_IN_HEADING.search(line)
            if m and not RANKED_HEADING.search(line):
                day = f"{default_day[:4]}-{MONTHS[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}"
            current = None
            if RANKED_HEADING.search(line) and not TASK_ID.search(line):
                current = []
                sections.append((default_day if re.search(r"week", line, re.I) else day, current))
        elif current is not None:
            for t in TASK_ID.findall(line):
                if t not in current:
                    current.append(t)
    return sections


def grade_ranking(answer, default_day):
    """Return (ok, details). ok is None when the answer has no ranked list to check."""
    tasks, profile = get_tasks("open", "")["tasks"], load_profile()
    checked, bad = [], []
    for day, ids in ranked_sections(answer, default_day):
        order = [t["id"] for t in rank_tasks(tasks, day, profile)["ranked"]]
        pos = {t: i for i, t in enumerate(order)}
        ids = [t for t in ids if t in pos]
        if len(ids) < 2:
            continue
        checked.append({"day": day, "ids": ids, "code_order": order[:len(ids) + 2]})
        bad += [{"day": day, "pair": [a, b]} for a, b in zip(ids, ids[1:]) if pos[a] > pos[b]]
    if not checked:
        return None, {"default_day": default_day, "sections": []}
    return not bad, {"default_day": default_day, "sections": checked, "out_of_order": bad}
