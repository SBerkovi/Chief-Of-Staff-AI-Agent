"""Generate the synthetic (fictional) dataset for the Chief-of-Staff agent.

Records are hand-designed, not random, so every evaluation prompt has a known
correct answer. Each record carries is_synthetic=true. Re-run this script to
reset the data (it also resets data/profile.json memory and the calendar outbox).

The scenario: "now" is Tue 2026-11-17 18:00. Tomorrow (Wed 11-18) contains
  * one overlap: TA office hours 13:00-14:00 vs thesis check-in 13:30-14:30
  * one under-scheduled task: lab slides + grading need 4.5h before 17:00, only 3.25h is free
  * one task due 09:00, before the user's no-work-before-10am rule
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).parent

EVENTS = [
    # id, title, start, end, location, attendees
    ("E01", "CMPT 422 lecture", "2026-11-17T09:00", "2026-11-17T09:50", "Hancock 2023", "Prof. Ortiz"),
    ("E02", "Thesis writing group", "2026-11-17T14:00", "2026-11-17T15:30", "Library 3rd floor", "Maya Patel; Jordan Lee"),
    ("E03", "CMPT 422 lecture", "2026-11-18T09:00", "2026-11-18T09:50", "Hancock 2023", "Prof. Ortiz"),
    ("E04", "Data Mining seminar", "2026-11-18T11:00", "2026-11-18T12:15", "Hancock 1010", "Prof. Ramirez"),
    ("E05", "TA office hours (CMPT 120)", "2026-11-18T13:00", "2026-11-18T14:00", "Hancock 2015", "CMPT 120 students"),
    ("E06", "Thesis check-in with Prof. Chen", "2026-11-18T13:30", "2026-11-18T14:30", "Hancock 3020", "Prof. Chen"),
    ("E07", "Lab meeting", "2026-11-18T16:00", "2026-11-18T17:00", "Hancock 3001", "Chen Lab"),
    ("E08", "Gym with Jordan", "2026-11-18T17:30", "2026-11-18T18:30", "McCann Center", "Jordan Lee"),
    ("E09", "CMPT 120 lab section (TA)", "2026-11-19T10:00", "2026-11-19T11:50", "Hancock 2015", "CMPT 120 students"),
    ("E10", "Data Mining seminar", "2026-11-20T11:00", "2026-11-20T12:15", "Hancock 1010", "Prof. Ramirez"),
    ("E11", "Department colloquium", "2026-11-20T15:00", "2026-11-20T16:00", "Student Center 3201", "CS department"),
]

TASKS = [
    # id, title, course, goal_tag, due, est_hours, priority, status
    ("T01", "Grade CMPT 120 Lab 7 submissions", "CMPT 120", "ta", "2026-11-18T17:00", 3.0, "high", "open"),
    ("T02", "Draft thesis literature-review chapter for Prof. Chen", "Thesis", "thesis", "2026-11-20T17:00", 6.0, "high", "open"),
    ("T03", "Data Mining HW4", "Data Mining", "coursework", "2026-11-19T23:59", 4.0, "medium", "open"),
    ("T04", "CMPT 422 reading response", "CMPT 422", "coursework", "2026-11-18T09:00", 1.0, "low", "open"),
    ("T05", "Prepare slides for lab meeting", "Thesis", "thesis", "2026-11-18T16:00", 1.5, "medium", "open"),
    ("T06", "Renew library books", "Personal", "admin", "2026-11-25T23:59", 0.25, "low", "open"),
    ("T07", "Submit conference travel form", "Thesis", "admin", "2026-11-30T17:00", 0.5, "low", "open"),
    ("T08", "Confirm TA section swap with Maya", "CMPT 120", "ta", "2026-11-16T17:00", 0.25, "medium", "done"),
    ("T09", "Run baseline experiments for thesis", "Thesis", "thesis", "2026-11-24T17:00", 5.0, "high", "open"),
    ("T10", "Update CV", "Personal", "admin", "2026-12-05T23:59", 1.0, "low", "open"),
    ("T11", "Data Mining project proposal", "Data Mining", "coursework", "2026-11-18T23:59", 2.0, "high", "open"),
    ("T12", "Write CMPT 120 midterm review sheet", "CMPT 120", "ta", "2026-11-23T12:00", 2.0, "medium", "open"),
]

PREFERENCES = {
    "work_day_start": "10:00",   # no focused-work blocks before 10am
    "work_day_end": "21:00",     # no focused-work blocks after 9pm
    "min_block_minutes": "30",
    "timezone": "America/New_York",
}

GOALS = [  # rank, goal, tag, importance bonus used by the daily-briefing scale
    (1, "Finish thesis literature review and baselines this semester", "thesis", 2),
    (2, "Meet every TA grading and office-hour commitment", "ta", 1),
    (3, "Keep coursework on schedule", "coursework", 0),
]


def main():
    with open(HERE / "events.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "start", "end", "location", "attendees", "is_synthetic"])
        for e in EVENTS:
            w.writerow([*e, "true"])

    with open(HERE / "tasks.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "course", "goal_tag", "due", "est_hours", "priority", "status", "is_synthetic"])
        for t in TASKS:
            w.writerow([*t, "true"])

    profile = {
        "name": "Sam (synthetic)",
        "role": "Graduate student: coursework, TA for CMPT 120, thesis research",
        "preferences": PREFERENCES,
        "goals": [{"rank": r, "goal": g, "tag": t, "importance_bonus": b} for r, g, t, b in GOALS],
        "decisions": [],
        "is_synthetic": True,
    }
    (HERE / "profile.json").write_text(json.dumps(profile, indent=2))
    (HERE / "outbox.json").write_text(json.dumps({"created_events": []}, indent=2))
    print(f"Wrote {len(EVENTS)} events, {len(TASKS)} tasks, profile.json, outbox.json")


if __name__ == "__main__":
    main()
