"""Real MCP client: connects to the calendar MCP server over stdio with the official MCP SDK.

Each call starts the server process, runs one MCP request, and closes it. This keeps the
synchronous agent loop simple; the cost is ~0.2-0.5 s of process start-up per call.

Every call has a time limit (MCP_TIMEOUT_S, default 10 s). Failures are raised as
McpUnavailable with a plain message, so the agent can tell the model the calendar is unavailable.

Fault injection for the failure evals (env FAULT):
  mcp_down     the server command points at a missing file, so the server never starts
  mcp_timeout  the server starts but its tools hang (calendar_server.py sleeps), so calls time out
"""
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client

SERVER = Path(__file__).resolve().parent / "calendar_server.py"
SERVER_NAME = "calendar"
_schema_cache = None


class McpUnavailable(RuntimeError):
    """The calendar MCP server could not be reached, failed, or timed out."""


def _timeout():
    return float(os.getenv("MCP_TIMEOUT_S", "10"))


async def _with_session(fn):
    fault = os.getenv("FAULT", "")
    server = SERVER.with_name("missing_server.py") if fault == "mcp_down" else SERVER
    env = {**get_default_environment(), "FAULT": fault}
    params = StdioServerParameters(command=sys.executable, args=[str(server)], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            return await fn(session)


def _run(fn, what):
    try:
        return asyncio.run(asyncio.wait_for(_with_session(fn), _timeout()))
    except (TimeoutError, asyncio.TimeoutError):
        raise McpUnavailable(f"calendar MCP server timed out after {_timeout():g} s ({what})") from None
    except McpUnavailable:
        raise
    except Exception as e:  # process failed to start, closed early, protocol error, ...
        msg = "; ".join(f"{type(x).__name__}: {x}" for x in _leaves(e))
        raise McpUnavailable(f"calendar MCP server unavailable ({what}): {msg[:200]}") from None


def _leaves(e):
    """The real errors inside (possibly nested) exception groups from the MCP SDK's task groups."""
    if isinstance(e, BaseExceptionGroup):
        return [leaf for x in e.exceptions for leaf in _leaves(x)]
    return [e]


def list_mcp_tools() -> list[dict]:
    """Tools the MCP server actually exposes, converted to the chat-completions tool schema."""
    global _schema_cache
    if _schema_cache is None or os.getenv("FAULT", "").startswith("mcp_"):
        async def go(s):
            return (await s.list_tools()).tools
        tools = _run(go, "list_tools")
        _schema_cache = [{"type": "function", "function": {
            "name": t.name,
            "description": f"[MCP server '{SERVER_NAME}'] {t.description or ''}",
            "parameters": _clean(t.inputSchema)}} for t in tools]
    return _schema_cache


def mcp_tool_names() -> set[str]:
    try:
        return {t["function"]["name"] for t in list_mcp_tools()}
    except McpUnavailable:
        return {"list_events", "create_event"}  # known names, so a failing server is still reported as MCP


def call_mcp_tool(name: str, arguments: dict):
    async def go(s):
        return await s.call_tool(name, arguments)
    res = _run(go, name)
    text = "\n".join(getattr(c, "text", "") for c in res.content)
    if res.isError:
        raise ValueError(f"MCP tool {name} failed: {text}")
    if res.structuredContent is not None:
        sc = res.structuredContent
        return sc.get("result", sc) if isinstance(sc, dict) else sc
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _clean(schema):
    """Drop the 'title' annotations the MCP SDK adds (some providers reject them).

    Keys inside 'properties' are parameter names, so a parameter called 'title' is kept.
    """
    if isinstance(schema, dict):
        out = {}
        for k, v in schema.items():
            if k == "title" and isinstance(v, str):
                continue
            out[k] = {name: _clean(p) for name, p in v.items()} if k == "properties" else _clean(v)
        return out
    if isinstance(schema, list):
        return [_clean(x) for x in schema]
    return schema
