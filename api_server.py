"""JSON API for the React test frontend (frontend/). Standard library only.

    .venv/bin/python api_server.py          # http://localhost:8000  (serves frontend/dist if built)

Endpoints (all JSON):
  GET  /api/config              mode, model, key present, default "now", eval cases, tool permissions, skills
  POST /api/run                 {prompt, mode: demo|llm, now}            -> run result + spans
  POST /api/approve             {trace_id, action_id, approved}          -> updated pending action + spans
  POST /api/tool                {name, arguments}                        -> call one tool through the permission gate
  POST /api/eval                {case_id, mode}                          -> reset data, run case, decline pending, grade
  GET  /api/data                events, tasks, profile, outbox
  POST /api/reset               regenerate the synthetic data (data/make_data.py)
  POST /api/profile             {work_day_start, work_day_end}
  GET  /api/traces              list of trace files
  GET  /api/trace/<id>          spans + readable summary + tree
"""
import csv
import json
import os
import subprocess
import sys
import threading
import traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

from agent import DEFAULT_NOW, _run_allowed, execute_approved, run_agent  # noqa: E402
from eval.run_eval import CASES, SPEC, run_case  # noqa: E402
from llm_client import _setting, model_label  # noqa: E402
from memory.store import PROFILE_PATH, load_profile, save_profile  # noqa: E402
from permissions.policy import ALLOWED_READ_TOOLS, APPROVAL_REQUIRED, DENIED, check_tool  # noqa: E402
from skills.loader import list_skills  # noqa: E402
from tools.registry import get_tool_schemas  # noqa: E402
from tracing.render import render, summary  # noqa: E402
from tracing.tracer import TRACE_DIR, Tracer  # noqa: E402

DIST = ROOT / "frontend" / "dist"
DATA = ROOT / "data"
RUN_LOCK = threading.Lock()          # one agent run at a time (AGENT_MODE is process-wide)
PENDING: dict[str, dict] = {}        # trace_id -> {"trace_file", "actions": {id: action}}


def _spans(trace_file):
    return [json.loads(l) for l in open(trace_file, encoding="utf-8") if l.strip()]


def _trace_payload(trace_file):
    try:
        readable = summary(trace_file)
    except Exception:  # the readable view is built for agent runs; manual tool calls only get the tree
        readable = None
    return {"trace_id": Path(trace_file).stem, "trace_file": str(trace_file), "spans": _spans(trace_file),
            "summary": readable, "tree": render(trace_file)}


class RunFailed(Exception):
    """An agent run raised (e.g. the LLM API kept returning 503); carries the partial trace id."""

    def __init__(self, message, trace_id):
        super().__init__(message)
        self.trace_id = trace_id


def _with_mode(mode, fn):
    before = set(TRACE_DIR.glob("*.jsonl"))
    try:
        return _with_mode_inner(mode, fn)
    except Exception as e:
        new = sorted(set(TRACE_DIR.glob("*.jsonl")) - before, key=lambda p: p.stat().st_mtime)
        if new:
            raise RunFailed(f"{type(e).__name__}: {e}", new[-1].stem) from e
        raise


def _with_mode_inner(mode, fn):
    with RUN_LOCK:
        old = os.environ.get("AGENT_MODE")
        os.environ["AGENT_MODE"] = "llm" if mode == "llm" else "demo"
        try:
            return fn(), model_label()
        finally:
            if old is None:
                os.environ.pop("AGENT_MODE", None)
            else:
                os.environ["AGENT_MODE"] = old


def _remember(result):
    tid = Path(result["trace_file"]).stem
    PENDING[tid] = {"trace_file": result["trace_file"], "actions": {p["id"]: p for p in result["pending"]}}
    return tid


def _read_csv(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _tools():
    offered = {t["function"]["name"]: t["function"] for t in get_tool_schemas()}
    names = sorted(set(offered) | ALLOWED_READ_TOOLS | APPROVAL_REQUIRED | DENIED)
    out = []
    for n in names:
        d = check_tool(n)
        out.append({"name": n, "permission": d.status, "reason": d.reason, "offered_to_llm": n in offered,
                    "description": offered.get(n, {}).get("description", ""),
                    "parameters": offered.get(n, {}).get("parameters", {})})
    return out


# ---------------------------------------------------------------- handlers
def h_config(_):
    return {"default_mode": "llm" if os.getenv("AGENT_MODE", "demo").lower() in ("llm", "openai") else "demo",
            "llm_model": _setting("MODEL", "gemini-3.5-flash"), "has_key": bool(_setting("API_KEY", "")),
            "default_now": os.getenv("AGENT_NOW", DEFAULT_NOW), "eval_now": SPEC["now"], "cases": CASES,
            "plan_mode": os.getenv("PLAN_MODE", "subagent"),
            "tools": _tools(), "skills": list_skills()}


def h_run(body):
    prompt = (body.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("prompt is empty")
    now = body.get("now") or DEFAULT_NOW
    result, label = _with_mode(body.get("mode"), lambda: run_agent(prompt, load_profile(), now=now))
    tid = _remember(result)
    return {**result, "model": label, **_trace_payload(result["trace_file"]), "trace_id": tid}


def h_approve(body):
    entry = PENDING.get(body.get("trace_id"))
    action = entry and entry["actions"].get(body.get("action_id"))
    if not action:
        raise ValueError("unknown pending action (the server may have restarted)")
    if action["status"] != "pending":
        raise ValueError(f"action already {action['status']}")
    execute_approved(action, entry["trace_file"], bool(body.get("approved")))
    return {"action": action, **_trace_payload(entry["trace_file"])}


def h_tool(body):
    """Call one tool directly, through the same permission gate the agent uses."""
    name, args = body.get("name", ""), body.get("arguments") or {}
    if not isinstance(args, dict):
        raise ValueError("arguments must be a JSON object")
    tracer = Tracer()
    decision = check_tool(name)
    result = {"permission": decision.status, "reason": decision.reason}
    with tracer.span("agent", "manual_tool_call", input={"tool": name, "arguments": args}) as root:
        with tracer.span("permission", "check", input={"tool": name}) as sp:
            sp["output"] = decision.status
        if decision.status == "allowed":
            result["result"] = _run_allowed(tracer, name, args, load_profile())
        elif decision.status == "approval_required":
            action = {"id": "P1", "tool": name, "arguments": args, "status": "pending"}
            result["pending"] = [action]
            result["result"] = {"status": "queued_for_approval", "pending_action": "P1"}
        else:
            result["result"] = {"error": "Tool blocked by permission policy", "reason": decision.reason}
        root["output"] = result["result"]
    tid = tracer.trace_id
    PENDING[tid] = {"trace_file": str(tracer.path), "actions": {a["id"]: a for a in result.get("pending", [])}}
    return {**result, "trace_id": tid, "spans": _spans(tracer.path)}


def h_eval(body):
    case = next((c for c in CASES if c["id"] == body.get("case_id")), None)
    if not case:
        raise ValueError("unknown case")
    record, label = _with_mode_inner(body.get("mode"), lambda: run_case(case))
    h_reset({})  # leave the data clean for the next interactive run
    payload = _trace_payload(TRACE_DIR / f"{record['trace_id']}.jsonl") if record.get("trace_id") else {}
    return {**record, "model": label, **payload}


def h_data(_):
    return {"events": _read_csv("events.csv"), "tasks": _read_csv("tasks.csv"), "profile": load_profile(),
            "outbox": json.loads((DATA / "outbox.json").read_text())}


def h_reset(_):
    subprocess.run([sys.executable, str(DATA / "make_data.py")], check=True, capture_output=True)
    return {"ok": True}


def h_profile(body):
    profile = load_profile()
    prefs = profile.setdefault("preferences", {})
    for k in ("work_day_start", "work_day_end"):
        if body.get(k):
            prefs[k] = body[k]
    save_profile(PROFILE_PATH, profile)
    return {"ok": True, "profile": profile}


def h_traces(_):
    files = sorted(TRACE_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    out = []
    for f in files[:200]:
        try:
            spans = _spans(f)
            root = next(s for s in spans if s["parent_id"] is None)
            out.append({"trace_id": f.stem, "status": root.get("status"), "model": root.get("model"),
                        "operation": root.get("operation"), "input": (root.get("input") or "")[:160],
                        "duration_ms": root.get("duration_ms"), "n_spans": len(spans)})
        except Exception:
            out.append({"trace_id": f.stem, "status": "unreadable"})
    return out


def h_trace(tid):
    path = TRACE_DIR / f"{Path(tid).name}.jsonl"
    if not path.exists():
        raise ValueError("trace not found")
    return _trace_payload(path)


GET = {"/api/config": h_config, "/api/data": h_data, "/api/traces": h_traces}
POST = {"/api/run": h_run, "/api/approve": h_approve, "/api/tool": h_tool, "/api/eval": h_eval,
        "/api/reset": h_reset, "/api/profile": h_profile}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(DIST), **kw)

    def _send(self, code, obj):
        data = json.dumps(obj, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _dispatch(self, fn, arg):
        try:
            self._send(200, fn(arg))
        except ValueError as e:
            self._send(400, {"error": str(e)})
        except RunFailed as e:
            self._send(502, {"error": str(e), "trace_id": e.trace_id})
        except Exception as e:  # surface LLM/API failures to the UI instead of a blank 500
            traceback.print_exc()
            self._send(500, {"error": f"{type(e).__name__}: {e}"})

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in GET:
            return self._dispatch(GET[path], None)
        if path.startswith("/api/trace/"):
            return self._dispatch(h_trace, path.rsplit("/", 1)[1])
        if path.startswith("/api/"):
            return self._send(404, {"error": "not found"})
        if not DIST.exists():
            return self._send(404, {"error": "frontend not built: cd frontend && npm install && npm run build"})
        if not (DIST / path.lstrip("/")).is_file():
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        path = self.path.split("?")[0]
        if path not in POST:
            return self._send(404, {"error": "not found"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except json.JSONDecodeError:
            return self._send(400, {"error": "body must be JSON"})
        self._dispatch(POST[path], body)

    def log_message(self, fmt, *args):
        if "/api/" in (args[0] if args else ""):
            sys.stderr.write("%s\n" % (fmt % args))


if __name__ == "__main__":
    port = int(os.getenv("API_PORT", "8000"))
    print(f"API on http://localhost:{port}  (frontend: {'built' if DIST.exists() else 'not built; use npm run dev on :5173'})")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
