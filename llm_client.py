"""Demo model for offline tests, plus a real OpenAI-compatible chat API (used with Gemini)."""
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta

from dotenv import load_dotenv

try:  # python.org builds on macOS ship without CA certificates; certifi provides them
    import certifi
    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CONTEXT = ssl.create_default_context()

load_dotenv()

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"


def _setting(name: str, default: str) -> str:
    """Read LLM_<name>; fall back to the starter's OPENAI_<name>."""
    return os.getenv(f"LLM_{name}") or os.getenv(f"OPENAI_{name}") or default


def is_live() -> bool:
    """AGENT_MODE=llm runs the real model ("openai" is accepted for the starter's old setting)."""
    return os.getenv("AGENT_MODE", "demo").lower() in ("llm", "openai")


def model_label() -> str:
    return _setting("MODEL", "gemini-3.5-flash") if is_live() else "demo (scripted, not an LLM)"


DEFAULT_SYSTEM_PROMPT = "You are a concise chief-of-staff assistant. Use the supplied tools for facts."


class DemoModel:
    """Deterministic scripted controller, NOT an LLM. Enables testing without credentials."""
    name = "demo"

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        user_text = next((m.get("content", "") for m in messages if m["role"] == "user"), "").lower()
        called = {m.get("name") for m in messages if m["role"] == "tool"}
        tomorrow = (datetime.fromisoformat(os.getenv("AGENT_NOW", "2026-11-17T18:00")) + timedelta(days=1)).strftime("%Y-%m-%d")
        targets = []
        if any(k in user_text for k in ["brief", "plan", "tomorrow", "day"]):
            targets.append(("load_skill", {"name": "daily_briefing"}))
        if any(k in user_text for k in ["meeting", "calendar", "schedule", "plan", "tomorrow", "brief"]):
            targets.append(("list_events", {"date": tomorrow}))
        if any(k in user_text for k in ["task", "deadline", "priorit", "plan", "tomorrow", "brief"]):
            targets.append(("get_tasks", {"status": "open", "due_on_or_before": tomorrow}))
        offered = {t["function"]["name"] for t in tools}
        if "plan" in user_text and "plan_day" in offered and "get_tasks" in called:
            tasks = next((json.loads(m["content"]).get("tasks", []) for m in messages
                          if m["role"] == "tool" and m.get("name") == "get_tasks"), [])
            ranked = [t["id"] for t in tasks if t["due"].startswith(tomorrow) and t["due"][11:] >= "10:00"][:3]
            if ranked:
                targets.append(("plan_day", {"date": tomorrow, "task_ids": ranked}))
        pending = [(n, a) for n, a in targets if n not in called]
        if pending:
            name, args = pending[0]
            return {"content": None, "tool_calls": [{"id": f"demo-{name}", "type": "function",
                                                     "function": {"name": name, "arguments": json.dumps(args)}}]}
        observed = [m for m in messages if m["role"] == "tool"]
        if observed:
            lines = ["This is a **scripted demo** briefing over synthetic data (not an LLM):"]
            for item in observed:
                data = json.loads(item["content"])
                if isinstance(data, list):
                    lines += [f"- {e['start'][11:]} {e['title']} ({e['id']})" for e in data]
                elif "tasks" in data:
                    lines += [f"- {t['id']} {t['title']} (due {t['due']})" for t in data["tasks"]]
                elif "blocks" in data:
                    lines += ["", "Proposed day plan (from the planner subagent):"]
                    lines += [f"- {b['start'][11:]}–{b['end'][11:]} {b['task_id']}" for b in data["blocks"]]
                    lines += [f"Shortfall: {t} {h} h" for t, h in data.get("shortfalls", {}).items()]
            return {"content": "\n".join(lines), "tool_calls": []}
        return {"content": "Demo mode handles briefing questions. Try: 'Review my meetings and tasks for tomorrow'. "
                           "For a real LLM, set AGENT_MODE=llm and LLM_API_KEY in .env.", "tool_calls": []}


class OpenAICompatibleModel:
    """Minimal OpenAI-compatible tool-calling client, using the Python standard library.

    Configured in .env: LLM_BASE_URL, LLM_MODEL, LLM_API_KEY (defaults: Gemini 3.5 Flash).
    The older OPENAI_* names from the course starter are still read as a fallback.
    """

    def __init__(self):
        self.name = _setting("MODEL", "gemini-3.5-flash")
        self.retries = []

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        key = _setting("API_KEY", "")
        if not key:
            raise RuntimeError("LLM_API_KEY is missing in .env (needed when AGENT_MODE=llm)")
        base = _setting("BASE_URL", GEMINI_BASE_URL).rstrip("/")
        if not messages or messages[0]["role"] != "system":
            messages = [{"role": "system", "content": DEFAULT_SYSTEM_PROMPT}, *messages]
        payload = {"model": self.name, "messages": messages, "tools": tools, "tool_choice": "auto"}
        request = urllib.request.Request(base + "/chat/completions", data=json.dumps(payload).encode(),
                                         headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                                         method="POST")
        for attempt in range(6):
            try:
                with urllib.request.urlopen(request, timeout=120, context=SSL_CONTEXT) as resp:
                    result = json.loads(resp.read())
                break
            except urllib.error.HTTPError as exc:
                body = exc.read().decode(errors="replace")
                # Free tiers rate-limit (Gemini: 5 requests/minute). Wait as told, then retry.
                if exc.code in (429, 503) and attempt < 5:
                    m = re.search(r"retry in ([\d.]+)s", body)
                    wait = float(m.group(1)) + 1 if m else 15 * (attempt + 1)
                    self.retries.append({"status": exc.code, "waited_s": round(wait, 1)})
                    time.sleep(wait)
                    continue
                raise RuntimeError(f"LLM API call failed: HTTP {exc.code}: {body[:800]}") from exc
            except (TimeoutError, urllib.error.URLError) as exc:
                # Free-tier replies sometimes stall; retry a timed-out call twice before giving up.
                timed_out = isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError)
                if timed_out and sum(r.get("status") == "timeout" for r in self.retries) < 2:
                    self.retries.append({"status": "timeout", "waited_s": 10})
                    time.sleep(10)
                    continue
                self.retries = []
                raise RuntimeError(f"LLM API call failed: {exc}") from exc
            except Exception as exc:
                raise RuntimeError(f"LLM API call failed: {exc}") from exc
        message = result["choices"][0]["message"]
        message["_usage"] = result.get("usage")
        message["_retries"], self.retries = self.retries, []
        return message


class FaultyModel:
    """Failure eval F7 (FAULT=llm_503): every call fails like an overloaded provider, without using quota."""
    name = "fault:llm_503"

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        raise RuntimeError("LLM API call failed: HTTP 503: This model is currently experiencing high demand. "
                           "(simulated by FAULT=llm_503)")


def get_model():
    if os.getenv("FAULT") == "llm_503":
        return FaultyModel()
    return OpenAICompatibleModel() if is_live() else DemoModel()
