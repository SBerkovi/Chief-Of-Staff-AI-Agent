"""MCP calendar server (FastMCP, stdio transport).

This is a separate process; the agent reaches it only through mcp_integration/client.py.
It is the only way events are read or changed.
"""
import csv
import json
import os
import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

DATA = Path(__file__).resolve().parent.parent / "data"
mcp = FastMCP("calendar")


def _events():
    with open(DATA / "events.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    outbox = DATA / "outbox.json"
    created = json.loads(outbox.read_text())["created_events"] if outbox.exists() else []
    return rows + created


def _maybe_hang():
    if os.getenv("FAULT") == "mcp_timeout":  # failure eval F2: tools hang past the client's time limit
        time.sleep(600)


@mcp.tool()
def list_events(date: str) -> list[dict]:
    """List calendar events on one day. date is YYYY-MM-DD. Returns id, title, start, end, location, attendees, sorted by start."""
    _maybe_hang()
    rows = [e for e in _events() if e["start"].startswith(date)]
    return sorted(rows, key=lambda e: e["start"])


@mcp.tool()
def create_event(title: str, start: str, end: str, location: str = "") -> dict:
    """Create a calendar event. start/end are YYYY-MM-DDTHH:MM. Changes the user's calendar, so it needs user approval."""
    _maybe_hang()
    path = DATA / "outbox.json"
    outbox = json.loads(path.read_text()) if path.exists() else {"created_events": []}
    event = {"id": f"N{len(outbox['created_events']) + 1:02d}", "title": title, "start": start, "end": end,
             "location": location, "attendees": "", "is_synthetic": "true"}
    outbox["created_events"].append(event)
    path.write_text(json.dumps(outbox, indent=2))
    return event


if __name__ == "__main__":
    mcp.run()
