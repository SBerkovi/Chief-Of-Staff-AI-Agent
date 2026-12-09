"""Show a JSONL trace in a readable form.

    python -m tracing.render traces/<id>.jsonl          # readable step-by-step summary (default)
    python -m tracing.render traces/<id>.jsonl --raw    # span tree (component, timing, status)
    python -m tracing.render traces/<id>.jsonl --raw --full   # span tree + raw inputs/outputs
    python -m tracing.render                            # newest trace in traces/
"""
import json
import re
import sys
import textwrap
from pathlib import Path

from tracing.tracer import TRACE_DIR

WIDTH = 100
# Estimated price per token (USD). gemini-3.5-flash matched $0.75 / 1M input and $3.75 / 1M output
# (thinking included) against the actual bill on 2026-11-30. Override with LLM_PRICE_IN / LLM_PRICE_OUT (per 1M).
PRICE_IN = float(__import__("os").getenv("LLM_PRICE_IN", "0.75")) / 1e6
PRICE_OUT = float(__import__("os").getenv("LLM_PRICE_OUT", "3.75")) / 1e6


def _load(path):
    """Spans in file order. Each span is written when it finishes, so siblings appear in the order
    they ran; sorting by start time is unreliable because timestamps tie at millisecond resolution."""
    return [json.loads(l) for l in open(path, encoding="utf-8")]


def _json(value):
    """Span inputs/outputs are stored as JSON strings (possibly truncated); parse when possible."""
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return value


def _args(d):
    return ", ".join(f"{k}={v!r}" if not isinstance(v, str) else f'{k}="{v}"' for k, v in (d or {}).items())


def _ms(ms):
    return f"{ms / 1000:.1f} s" if ms >= 1000 else f"{ms:.0f} ms"


def _summarize(tool, out):
    """Turn a tool result into a few readable lines."""
    if isinstance(out, dict) and "error" in out:
        return [f"ERROR: {out['error']}" + (f" ({out['reason']})" if out.get("reason") else "")]
    if isinstance(out, dict) and out.get("status") == "queued_for_approval":
        return [f"queued as pending action {out.get('pending_action')} (not executed)"]
    if tool == "load_skill" and isinstance(out, str) and out.startswith('{"skill"'):
        # Stored output was cut at the tracer's 4000-char limit (the model got the whole skill): read what is there.
        name = re.search(r'"skill": "([^"]+)"', out)
        heads = re.findall(r"\\n## ([^\\]+)", out)
        return [f'loaded skill "{name.group(1) if name else "?"}" (trace copy truncated at 4000 chars)',
                "sections: " + " · ".join(heads)]
    if tool == "load_skill" and isinstance(out, dict):
        text = out.get("instructions", "")
        heads = [l.lstrip("# ").strip() for l in text.splitlines() if l.startswith("## ")]
        return [f'loaded skill "{out.get("skill")}" ({len(text.splitlines())} lines)',
                "sections: " + " · ".join(heads)] if heads else [f'loaded skill "{out.get("skill")}"']
    if tool == "list_events" and isinstance(out, list):
        if not out:
            return ["no events"]
        return [f"{len(out)} events:"] + [f"  {e['start'][11:16]}–{e['end'][11:16]}  {e['id']}  {e['title']}" for e in out]
    if tool == "get_tasks" and isinstance(out, dict) and "ranked" in out:  # for_date: ranked by code
        lines = [f"{len(out['ranked'])} tasks ranked by code for {out.get('ranked_for')} (score U×I, ties: earlier due):"]
        lines += [f"  #{t['rank']:<2} {t['id']}  score {t['score']:>2} ({t['urgency']}×{t['importance']})  "
                  f"due {t['due'][5:10]} {t['due'][11:16]}  {t['est_hours']:>4}h  {t['title']}" for t in out["ranked"]]
        before = out.get("due_before_this_day") or []
        if before:
            lines.append("  due before this day: " + ", ".join(t["id"] for t in before))
        if out.get("no_due_date"):
            lines.append("  no due date: " + ", ".join(t["id"] for t in out["no_due_date"]))
        return lines
    if tool == "get_tasks" and isinstance(out, dict):
        tasks = out.get("tasks", [])
        return [f"{len(tasks)} tasks:"] + [
            f"  {t['id']}  due {t['due'][5:10]} {t['due'][11:16]}  {t['priority']:<6} {t['goal_tag']:<10} {t['est_hours']:>4}h  {t['title']}"
            for t in tasks]
    if tool == "find_free_slots" and isinstance(out, dict):
        slots = "  ".join(f"{s['start'][11:16]}–{s['end'][11:16]}" for s in out.get("slots", []))
        before = out.get("free_hours_before_declined_times_removed")
        extra = f" (was {before} h before declined times were removed)" if before is not None else ""
        return [f"work window {out.get('work_window')}, free {out.get('total_free_hours')} h{extra}:", f"  {slots}"]
    if tool == "get_academic_calendar" and isinstance(out, dict):
        es = out.get("entries", [])
        head = f"{len(es)} entries from the real Marist calendar (retrieved {out.get('retrieved')}):" if es else "no academic-calendar entries for these dates"
        return [head] + [f"  {e['start']}{'–' + e['end'] if e['end'] != e['start'] else ''}  {'NO CLASSES  ' if e['no_classes'] else ''}{e['event']}" for e in es]
    if tool == "check_plan" and isinstance(out, dict):
        head = "plan OK, no violations" if out.get("ok") else f"{len(out.get('violations', []))} violation(s):"
        lines = [head] + [f"  block {v['block']} {v.get('task_id')} {str(v.get('start'))[11:16]}–{str(v.get('end'))[11:16]}: "
                          f"{v['rule']} ({v['detail']})" for v in out.get("violations", [])]
        short = [c for c in out.get("coverage", []) if c.get("shortfall_hours")]
        lines.append("  shortfalls (computed): " + (", ".join(f"{c['task_id']} {c['shortfall_hours']} h" for c in short) or "none"))
        return lines
    if tool == "plan_day" and isinstance(out, dict) and "blocks" in out:
        lines = [f"{len(out['blocks'])} verified blocks (outcome: {out.get('outcome')}, "
                 f"planner LLM calls: {out.get('planner_llm_calls')}):"]
        lines += [f"  {b['start'][11:16]}–{b['end'][11:16]}  {b['task_id']}" for b in out["blocks"]]
        lines.append("  shortfalls (computed): " + (", ".join(f"{t} {h} h" for t, h in out.get("shortfalls", {}).items()) or "none"))
        if out.get("removed_by_guard"):
            lines.append(f"  guard removed {len(out['removed_by_guard'])} block(s): "
                         + "; ".join(f"{b['task_id']} {b['start'][11:16]} ({', '.join(b['rules'])})" for b in out["removed_by_guard"]))
        return lines
    if tool == "create_event" and isinstance(out, dict):
        return [f"created {out.get('id')}: {out.get('start')}–{out.get('end')[11:]} {out.get('title')}"]
    s = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
    return [s[:300] + ("…" if len(s) > 300 else "")]


def _subagent_lines(children):
    """The planner subagent's own steps, shown under the plan_day call."""
    lines, step = [], 0
    for c in children:
        op = c["operation"]
        if c["component"] == "subagent" and op == "handoff":
            brief = _json(c.get("input")) or {}
            ids = [t.get("id") for t in brief.get("tasks_in_priority_order", [])] if isinstance(brief, dict) else []
            lines.append(f"    ┌ HANDOFF to planner subagent: date {brief.get('date') if isinstance(brief, dict) else '?'}, tasks {', '.join(ids)}")
        elif c["component"] == "llm":
            step += 1
            o = _json(c.get("output")) or {}
            calls = [x["name"] for x in o.get("tool_calls", [])] if isinstance(o, dict) else []
            what = "calls " + ", ".join(calls) if calls else "returns its plan (JSON)"
            if c["status"] == "error":
                what = "LLM CALL FAILED: " + c.get("error", "")[:160]
            u = c.get("usage") or {}
            lines.append(f"    │ planner step {step} ({_ms(c['duration_ms'])}, {u.get('prompt_tokens', '?')} in / "
                         f"{u.get('completion_tokens', '?')} out): {what}")
        elif c["component"] == "tool" and op.startswith("call:"):
            name = op[5:]
            res = _summarize(name, _json(c.get("output")))
            lines.append(f"    │   {name}: {res[0]}")
            lines += [f"    │   {l}" for l in res[1:6]]
        elif c["component"] == "subagent" and op == "verify_plan":
            o = _json(c.get("output")) or {}
            lines.append(f"    └ VERIFIED BY CODE: outcome {o.get('outcome')}, ok {o.get('ok')}"
                         + (f", removed {len(o.get('removed_by_guard') or [])} block(s)" if o.get("removed_by_guard") else ""))
        elif c["component"] == "mcp":
            lines.append(f"    │ (read {op.replace('call:', '')} via MCP, {_ms(c['duration_ms'])}"
                         f"{', FAILED' if c['status'] == 'error' else ''})")
    return lines


def summary(path):
    spans = _load(path)
    root = next(s for s in spans if s["parent_id"] is None)
    llm = [s for s in spans if s["component"] == "llm" and s["parent_id"] == root["span_id"]]
    sub = [s for s in spans if s["component"] == "llm" and s["parent_id"] != root["span_id"]]  # planner subagent
    tin = sum((s.get("usage") or {}).get("prompt_tokens") or 0 for s in llm + sub)
    tout = sum((s.get("usage") or {}).get("completion_tokens") or 0 for s in llm + sub)
    # Gemini's thinking tokens are only in total_tokens; they are billed at the output price.
    think = sum(max(0, (u.get("total_tokens") or 0) - (u.get("prompt_tokens") or 0) - (u.get("completion_tokens") or 0))
                for u in ((s.get("usage") or {}) for s in llm + sub))
    cost = tin * PRICE_IN + (tout + think) * PRICE_OUT

    out = []
    rule = "─" * WIDTH
    out += [rule, f"TRACE {root['trace_id']}",
            f"Model: {root.get('model')}   Simulated now: {root.get('now')}   "
            f"Total: {_ms(root['duration_ms'])}   LLM calls: {len(llm)}{f' + {len(sub)} planner' if sub else ''}   "
            f"Tokens (all calls): {tin:,} in / {tout:,} out + {think:,} thinking   ~${cost:.3f}   "
            f"Status: {root.get('stopped_reason', root['status'])}",
            rule, "USER REQUEST"]
    out += ["  " + l for l in textwrap.wrap(_json(root.get("input")) or "", WIDTH - 2)]

    top = [s for s in spans if s["parent_id"] == root["span_id"]]  # file order = execution order
    steps, setup = [], []
    for s in top:
        if s["component"] == "llm":
            steps.append({"llm": s, "rest": []})
        elif steps:
            steps[-1]["rest"].append(s)
        else:
            setup.append(s)

    for s in setup:
        if s["component"] == "memory":
            mem = _json(s.get("output")) or {}
            prefs = mem.get("preferences", {}) if isinstance(mem, dict) else {}
            goals = [g.get("tag") for g in mem.get("goals", [])] if isinstance(mem, dict) else []
            out += ["", f"SETUP  memory loaded: work day {prefs.get('work_day_start')}–{prefs.get('work_day_end')}, "
                        f"goals {', '.join(goals)}"]
        elif s["operation"] == "list_tools":
            o = _json(s.get("output"))
            if s["status"] == "error":
                out += [f"SETUP  MCP calendar server FAILED ({_ms(s['duration_ms'])}): {s.get('error', '')[:200]}",
                        "       continuing with local tools only"]
                continue
            names = o.get("mcp_server_tools") if isinstance(o, dict) else [n for n in o if n in ("list_events", "create_event")]
            out += [f"SETUP  MCP calendar server connected ({_ms(s['duration_ms'])}), tools: {', '.join(names)}"]

    for i, step in enumerate(steps):
        s = step["llm"]
        o = _json(s.get("output")) or {}
        calls = o.get("tool_calls", []) if isinstance(o, dict) else []
        u = s.get("usage") or {}
        out += ["", rule, f"STEP {i + 1}   model thought for {_ms(s['duration_ms'])}   "
                          f"({u.get('prompt_tokens', '?')} tokens in, {u.get('completion_tokens', '?')} out)"]
        if s.get("rate_limit_retries"):
            out.append(f"  (waited for rate limit: {s['rate_limit_retries']})")
        if s["status"] == "error":
            out.append(f"  LLM CALL FAILED: {s.get('error', '')[:400]}")
            continue
        if not calls:
            out.append("  Model decided: no more tools, write the final answer.")
            continue
        out.append(f"  Model decided to call {len(calls)} tool{'s' if len(calls) > 1 else ''}:")
        checks = [x for x in step["rest"] if x["operation"] == "check"]
        runs = [x for x in step["rest"] if x["operation"].startswith("call:")]
        for call in calls:
            name = call["name"]
            args = _json(call.get("arguments"))
            check = next((c for c in checks if (_json(c["input"]) or {}).get("tool") == name), None)
            if check:
                checks.remove(check)
            decision = check.get("output") if check else "?"
            run = next((r for r in runs if r["operation"] == f"call:{name}"), None)
            if run:
                runs.remove(run)
            where = {"mcp": "MCP server", "skill": "skill", "tool": "local tool",
                     "subagent": "planner subagent"}.get(run["component"], "") if run else ""
            out += ["", f"  → {name}({_args(args) if isinstance(args, dict) else args})"]
            out.append(f"    permission: {decision}" + (f"   ran as: {where}, {_ms(run['duration_ms'])}" if run else ""))
            if run:
                children = [x for x in spans if x["parent_id"] == run["span_id"]]
                if run["component"] == "subagent":
                    out += _subagent_lines(children)
                else:
                    for child in children:
                        out.append(f"    (inside: {child['operation'].replace('call:', '')} via MCP, {_ms(child['duration_ms'])}"
                                   f"{', FAILED' if child['status'] == 'error' else ''})")
                lines = _summarize(name, _json(run.get("output")))
            elif decision == "approval_required":
                lines = ["queued for the user's approval; not executed"]
                pre = next((x for x in step["rest"] if x["operation"] == f"precheck:{name}"
                            and _json(x.get("input")) == args), None)
                if pre:
                    warns = _json(pre.get("output")) or []
                    lines.append("code pre-check: " + ("; ".join(warns) if warns else "no problems"))
            elif decision == "denied":
                lines = ["blocked by the permission policy"]
            else:
                lines = []
            if lines:
                out += ["    result: " + lines[0]] + ["    " + l for l in lines[1:]]

    writes = [s for s in spans if s["component"] == "memory" and s["operation"] == "write"]
    approvals = [s for s in spans if s["operation"] == "user_approval"]
    if approvals:
        out += ["", rule, "AFTER THE ANSWER: USER APPROVALS"]
        for a in approvals:
            act = (_json(a["input"]) or {}).get("action", {})
            out.append(f"  {act.get('id')} {act.get('tool')} {_args(act.get('arguments'))}  →  {a.get('output')}")
        if writes:
            out.append(f"  memory: {len(writes)} decision(s) saved to data/profile.json")

    out += ["", rule, "FINAL ANSWER", ""]
    final = _json(llm[-1].get("output")).get("text") if llm and isinstance(_json(llm[-1].get("output")), dict) else None
    if root["status"] == "ok" and isinstance(root.get("output"), str) and root["output"]:
        final = root["output"]  # the answer as returned, including the code-written approval list
    out.append(final or _json(root.get("output")) or "(none)")
    if final and len(llm[-1].get("output", "")) >= 4000:
        out.append("\n[answer truncated by the tracer at 4,000 characters]")
    out.append(rule)
    return "\n".join(out)


def render(path, full=False):
    """Compact span tree (used by run.py)."""
    spans = _load(path)
    kids = {}
    for s in spans:
        kids.setdefault(s["parent_id"], []).append(s)
    lines = [f"Execution tree  trace_id={spans[0]['trace_id']}"]

    def label(s):
        bits = [f"[{s['component']}] {s['operation']}", _ms(s["duration_ms"]), s["status"]]
        if s["component"] == "llm" and s.get("output"):
            o = _json(s["output"])
            calls = ", ".join(c["name"] for c in o.get("tool_calls", [])) if isinstance(o, dict) else ""
            u = s.get("usage") or {}
            bits.append(f"→ {calls or 'final answer'}  ({u.get('prompt_tokens')} in, {u.get('completion_tokens')} out tok)")
        elif s["operation"] in ("check", "user_approval"):
            bits.append(f"{(_json(s['input']) or {}).get('tool', '')} → {s.get('output')}")
        elif s["operation"].startswith("call:") and s.get("input"):
            bits.append(s["input"])
        return "  ".join(bits)

    def walk(pid, prefix):
        ch = kids.get(pid, [])
        for i, s in enumerate(ch):
            last = i == len(ch) - 1
            lines.append(prefix + ("└─ " if last else "├─ ") + label(s))
            pad = prefix + ("   " if last else "│  ")
            if full:
                for key in ("input", "output"):
                    v = _json(s.get(key))
                    if v is None:
                        continue
                    txt = v if isinstance(v, str) else json.dumps(v, indent=2, ensure_ascii=False)
                    body = txt.splitlines()
                    lines.append(pad + f"   {key}:")
                    lines.extend(pad + "     " + l for l in body[:40])
                    if len(body) > 40:
                        lines.append(pad + f"     … ({len(body) - 40} more lines)")
            walk(s["span_id"], pad)

    walk(None, "")
    return "\n".join(lines)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = args[0] if args else max(TRACE_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    print(render(path, full="--full" in sys.argv) if "--raw" in sys.argv else summary(path))
