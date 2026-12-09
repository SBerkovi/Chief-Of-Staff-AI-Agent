---
name: daily_briefing
description: Build a briefing for one day — meetings, top three tasks by urgency x importance, conflicts, and a proposed day plan. Load when the user asks to review a day, their meetings and tasks, priorities, or how to organize a day.
---

# Daily briefing

**Answer what was asked.** A full briefing (all five parts, with a plan) is for requests to review or organize
a day, plan it, or book it. A narrower question gets only its part: "what meetings" → part 1; "any conflicts"
→ the conflicts (with the meetings involved); "most important tasks" / "priorities" → the ranking. For those,
skip step 4: do not call `plan_day` or `check_plan`. You may end by offering a plan.

Follow these steps in order. Use tools for every fact; never invent events or tasks.

## 1. Gather
- `list_events(date)` for the briefing day (MCP calendar server).
- `get_tasks(status="open", due_on_or_before=<briefing day + 7 days>, for_date=<briefing day>)`: code scores
  and ranks the tasks for that day (`ranked`, with `rank`, `urgency`, `importance`, `score`) and lists the ones
  due earlier in `due_before_this_day`.
- `get_academic_calendar(start_date=<briefing day>, end_date=<briefing day>)` (real Marist calendar).

## 2. Score each open task (the scale)
**Code computes this scale.** Use the order and the scores that `get_tasks(for_date=D)` returns: the top three
are `rank` 1–3. Do not re-rank, re-score or reorder them, in any list (top three, a priority summary, a week
summary). For a plan over several days, call `get_tasks` with `for_date` set to each day you rank; a summary for
the whole period uses the ranking for its first day. The scale below explains the numbers to the user.

Only rank tasks due **on or after** the briefing day. Tasks due before it are listed
separately as "due before this day — check status".

**Urgency U (1–5)**, from the due date relative to the briefing day D:

| U | Due |
|---|-----|
| 5 | on D |
| 4 | D+1 |
| 3 | D+2 to D+3 |
| 2 | D+4 to D+7 |
| 1 | later |

**Importance I (1–5)** = priority base (high 3, medium 2, low 1) + the goal bonus
stored in memory for the task's `goal_tag` (thesis +2, ta +1, others +0), capped at 5.

**Score = U × I.** Ties: earlier due datetime first. The top three are the three highest
scores. Cite task ID, due date and the score (`U×I`) for each.

## 3. Check the schedule
- **Conflicts:** any two events on D whose times overlap. Give both IDs and the overlap window.
- **Academic calendar:** if the day has a holiday, break, exam period or modified schedule, say so
  first and cite it as "Marist academic calendar". On a no-classes day, scheduled classes and TA
  sessions on the calendar may not happen; flag them for the user to confirm instead of planning around them.
- **Rule breaks:** any task due on D before `work_day_start` (it must be done the evening before).
- **Under-scheduled work:** report only the shortfalls computed by code (`plan_day` or
  `check_plan`, step 4). Never compute or estimate a shortfall yourself.

## 4. Propose a plan
Use whichever planning tool you were given:
- **`plan_day` available:** call `plan_day(date, task_ids=<top three, ranked>)`. The planner
  subagent builds the plan and code verifies it. Present exactly the blocks it returns and only
  the shortfalls it returns. Do not add, move or extend blocks.
- **`check_plan` available:** call `find_free_slots(date, 30)`, draft blocks for the top three
  (earliest deadline first, only inside free slots, **each block ending at or before its task's
  due time**), then call `check_plan(date, blocks, task_ids, shortfalls)`. Fix every violation
  and call it again; present only a plan that returned `ok: true`.
- **Neither available:** call `find_free_slots(date, 30)` and place blocks for the top three,
  earliest deadline first, only inside free slots, each block ending at or before its task's due time.

Then:
- Suggest a fix for each conflict (which meeting to move or shorten), but do not act on it.
- Offer to add the blocks to the calendar. Only call `create_event` if the user asked you to
  put blocks on the calendar; it is gated and queued for the user's approval. Create exactly
  the planned blocks, with the task ID in the title (e.g. "T01: Grade Lab 7").

## 5. Answer format (keep it under ~250 words)
1. **Tomorrow's meetings** — one line each: time, title, ID. Start with any academic-calendar note for the day.
2. **Top three** — `ID · title · due · score U×I`.
3. **Flags** — conflicts, rule breaks, shortfalls.
4. **Proposed day plan** — one block per line, exactly in this form (the times, then the task ID):
   `- 10:00–11:00 T05 Prepare slides`
5. **Pending actions** — anything waiting for approval.
