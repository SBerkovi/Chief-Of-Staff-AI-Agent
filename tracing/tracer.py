"""JSONL tracer: one file per run in traces/, one line per finished span.

Fields: trace_id, span_id, parent_id, component, operation, status, start, duration_ms,
input, output (+ extra attributes such as model, usage, permission).

Redaction: every span is redacted before it is written. API keys (the configured key itself, Google
"AIza…" keys, "sk-…" keys, Bearer tokens), email addresses and phone numbers are replaced with
[REDACTED:<kind>]. Each span records which kinds were removed in "redacted".
"""
import json
import os
import re
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

TRACE_DIR = Path(os.getenv("TRACE_DIR") or Path(__file__).resolve().parent.parent / "traces")


REDACTIONS = [
    ("api_key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("api_key", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}")),
    ("token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{16,}")),
    ("email", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")),
    ("phone", re.compile(r"(?<![\d-])(?:\+?1[\s.\-]?)?\(?\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4}(?![\d-])")),
]


def redact(text):
    """Return (redacted text, sorted kinds removed)."""
    found = set()
    for name in ("LLM_API_KEY", "OPENAI_API_KEY"):
        key = os.getenv(name)
        if key and len(key) >= 8 and key in text:
            text, found = text.replace(key, "[REDACTED:api_key]"), found | {"api_key"}
    for kind, rx in REDACTIONS:
        text, n = rx.subn(f"[REDACTED:{kind}]", text)
        if n:
            found.add(kind)
    return text, sorted(found)


def _short(obj, limit=4000):
    s = obj if isinstance(obj, str) else json.dumps(obj, default=str)
    return s if len(s) <= limit else s[:limit] + f"... [truncated {len(s) - limit} chars]"


class Tracer:
    def __init__(self, path=None):
        """path: append to an existing trace file (e.g. approvals after the run)."""
        TRACE_DIR.mkdir(exist_ok=True)
        if path:
            self.path = Path(path)
            self.trace_id = self.path.stem
        else:
            self.trace_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
            self.path = TRACE_DIR / f"{self.trace_id}.jsonl"
        self._stack = []

    @contextmanager
    def span(self, component, operation, input=None, **attrs):
        span = {"trace_id": self.trace_id, "span_id": uuid.uuid4().hex[:8],
                "parent_id": self._stack[-1]["span_id"] if self._stack else None,
                "component": component, "operation": operation,
                "start": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "input": None if input is None else _short(input), **attrs}
        self._stack.append(span)
        t0 = time.perf_counter()
        try:
            yield span
            span.setdefault("status", "ok")
        except Exception as e:
            span["status"] = "error"
            span["error"] = repr(e)
            raise
        finally:
            span["duration_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            if "output" in span:
                span["output"] = _short(span["output"])
            self._stack.pop()
            line, kinds = redact(json.dumps(span, default=str))
            if kinds:  # note what was removed, so the redaction itself is visible in the trace
                line = line[:-1] + f', "redacted": {json.dumps(kinds)}}}'
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(line + "\n")
