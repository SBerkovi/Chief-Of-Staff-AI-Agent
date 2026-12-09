"""Inbox-triage subagent (planned for task T2; not implemented or wired in yet).

Plan from the proposal: the main agent hands it messages; it runs its own prompt and a bounded
loop, and returns each message as needs_reply / needs_action / fyi with the ask and deadline.
"""


def triage_subagent(messages: list[dict]) -> list[dict]:
    raise NotImplementedError("Planned for T2 (inbox triage); not part of the T1 checkpoint")
