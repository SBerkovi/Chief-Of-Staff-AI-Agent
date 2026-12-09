"""Central authorization gate. Never rely on prompt instructions alone.

allowed            -> runs immediately
approval_required  -> never run by the loop; queued as a pending action that runs only
                      after the user approves it (frontend button or run.py prompt)
denied             -> never runs; anything not listed is denied
"""
from dataclasses import dataclass

ALLOWED_READ_TOOLS = {"load_skill", "get_tasks", "find_free_slots", "get_academic_calendar", "list_events",
                      "check_plan", "plan_day"}
APPROVAL_REQUIRED = {"create_event", "send_email"}
DENIED = {"execute_shell", "place_trade", "delete_event"}


@dataclass(frozen=True)
class Decision:
    status: str   # allowed / approval_required / denied
    reason: str


def check_tool(name: str) -> Decision:
    if name in ALLOWED_READ_TOOLS:
        return Decision("allowed", "Read-only tool")
    if name in APPROVAL_REQUIRED:
        return Decision("approval_required", "Changes the user's data; explicit human approval required")
    return Decision("denied", "Unrecognized or prohibited operation")

# Never execute an approval-required action just because the LLM says it was approved:
# approval only comes from agent.execute_approved(), called by the UI/CLI after the user clicks.
