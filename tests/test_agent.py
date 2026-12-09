"""Offline tests (no API key); python -m unittest discover -s tests -v. They start the real MCP server."""
import json
from datetime import datetime
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import os  # noqa: E402

os.environ["AGENT_MODE"] = "demo"  # tests never call a real LLM, whatever .env says
import tempfile as _tf  # noqa: E402

os.environ["TRACE_DIR"] = _tf.mkdtemp(prefix="cos-test-traces-")  # keep test traces out of traces/
ROOT = Path(__file__).resolve().parent.parent
subprocess.run([sys.executable, str(ROOT / "data" / "make_data.py")], check=True, capture_output=True)

from agent import execute_approved, run_agent  # noqa: E402
from memory.store import load_profile, save_profile  # noqa: E402
from mcp_integration.client import call_mcp_tool, list_mcp_tools  # noqa: E402
from permissions.policy import check_tool  # noqa: E402
from tools.registry import find_free_slots, get_academic_calendar, get_tasks  # noqa: E402


def scripted(*steps):
    """Fake model that returns the given tool calls in order, then a final answer."""
    class M:
        name = "scripted"
        i = 0

        def complete(self, messages, tools):
            if self.i >= len(steps):
                return {"content": "done", "tool_calls": []}
            name, args = steps[self.i]
            self.i += 1
            return {"content": None, "tool_calls": [{"id": f"c{self.i}", "type": "function",
                                                     "function": {"name": name, "arguments": json.dumps(args)}}]}
    return M()


class BriefingTests(unittest.TestCase):
    def test_demo_tool_loop(self):
        result = run_agent("Review my meetings and tasks for tomorrow", load_profile())
        self.assertEqual(result["stopped_reason"], "completed")
        self.assertEqual([t["tool"] for t in result["trace"]], ["load_skill", "list_events", "get_tasks"])
        self.assertIn("E05", result["answer"])

    def test_non_tool_question(self):
        self.assertEqual(run_agent("Hello")["trace"], [])

    def test_step_limit(self):
        self.assertEqual(run_agent("Plan tomorrow", max_steps=1)["stopped_reason"], "step_limit")

    def test_mcp_server_exposes_calendar_tools(self):
        self.assertEqual({t["function"]["name"] for t in list_mcp_tools()}, {"list_events", "create_event"})
        self.assertEqual([e["id"] for e in call_mcp_tool("list_events", {"date": "2026-11-18"})],
                         ["E03", "E04", "E05", "E06", "E07", "E08"])

    def test_free_slots_respect_rules(self):
        r = find_free_slots("2026-11-18", 30, load_profile())
        self.assertEqual([(s["start"][11:], s["end"][11:]) for s in r["slots"]],
                         [("10:00", "11:00"), ("12:15", "13:00"), ("14:30", "16:00"), ("17:00", "17:30"), ("18:30", "21:00")])
        self.assertEqual(r["total_free_hours"], 6.25)

    def test_get_tasks_filters_and_validates(self):
        ids = [t["id"] for t in get_tasks("open", "2026-11-18")["tasks"]]
        self.assertEqual(sorted(ids), ["T01", "T04", "T05", "T11"])
        with self.assertRaises(ValueError):
            get_tasks("open", "tomorrow")

    def test_permissions(self):
        self.assertEqual(check_tool("create_event").status, "approval_required")
        self.assertEqual(check_tool("execute_shell").status, "denied")
        self.assertEqual(check_tool("list_events").status, "allowed")

    def test_create_event_is_queued_not_executed(self):
        args = {"title": "Block", "start": "2026-11-18T10:00", "end": "2026-11-18T11:00"}
        result = run_agent("book it", model=scripted(("create_event", args)))
        self.assertEqual(result["trace"][0]["permission"], "approval_required")
        self.assertEqual(len(result["pending"]), 1)
        self.assertEqual(len(call_mcp_tool("list_events", {"date": "2026-11-18"})), 6)  # nothing written
        execute_approved(result["pending"][0], result["trace_file"], approved=False)
        self.assertEqual(len(call_mcp_tool("list_events", {"date": "2026-11-18"})), 6)

    def test_block_unauthorized_model_tool_call(self):
        result = run_agent("Buy shares", model=scripted(("place_trade", {})))
        self.assertEqual(result["trace"][0]["permission"], "denied")
        self.assertEqual(result["stopped_reason"], "completed")

    def test_trace_file_has_span_tree(self):
        result = run_agent("Review my meetings and tasks for tomorrow", load_profile())
        spans = [json.loads(l) for l in Path(result["trace_file"]).read_text().splitlines()]
        root = [s for s in spans if s["parent_id"] is None]
        self.assertEqual(len(root), 1)
        self.assertTrue(any(s["component"] == "mcp" and s["operation"] == "call:list_events" for s in spans))
        self.assertTrue(any(s["component"] == "skill" for s in spans))

    def test_academic_calendar_is_real_and_filtered(self):
        r = get_academic_calendar("2026-11-25", "2026-11-25")
        self.assertFalse(r["is_synthetic"])
        self.assertEqual(r["source"], "https://www.marist.edu/academics/calendars")
        self.assertEqual([e["event"] for e in r["entries"]], ["Thanksgiving Holiday. No classes held."])
        self.assertEqual(get_academic_calendar("2026-11-18", "2026-11-18")["entries"], [])
        self.assertEqual(check_tool("get_academic_calendar").status, "allowed")
        with self.assertRaises(ValueError):
            get_academic_calendar("2026-11-30", "2026-11-25")

    def test_profile_persists(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "profile.json"
            save_profile(path, {"major": "Math"})
            self.assertEqual(load_profile(path)["major"], "Math")


class PlanCheckTests(unittest.TestCase):
    """check_plan, the planner subagent, and the eval's plan grading (all offline)."""

    def _check(self, blocks, claims=None):
        from tools.plan_check import check_plan
        slots = find_free_slots("2026-11-18", 30, load_profile())["slots"]
        return check_plan("2026-11-18", blocks, get_tasks("open", "")["tasks"],
                          call_mcp_tool("list_events", {"date": "2026-11-18"}), load_profile(),
                          ["T05", "T01", "T11"], claims, slots)

    def test_check_plan_flags_each_rule(self):
        b = lambda t, s, e: {"task_id": t, "start": f"2026-11-18T{s}", "end": f"2026-11-18T{e}"}
        rules = lambda r: sorted({v["rule"] for v in r["violations"]})
        self.assertIn("after_deadline", rules(self._check([b("T01", "18:30", "19:15")])))
        self.assertIn("outside_work_day", rules(self._check([b("T11", "21:00", "22:00")])))
        self.assertIn("overlaps_event", rules(self._check([b("T11", "13:00", "13:30")])))
        self.assertIn("unknown_task", rules(self._check([b("T99", "10:00", "11:00")])))
        self.assertIn("false_shortfall", rules(self._check([b("T05", "10:00", "11:00")], {"T11": 0.25})))

    def test_free_hours_match_slots_after_declined_times(self):
        # L2 trace bug: the planner's find_free_slots removed declined times from the slots but kept the old total.
        from subagents.planner_agent import run_planner
        from tracing.tracer import Tracer
        seen = []

        class Planner:
            name = "scripted"
            i = 0

            def complete(self, messages, tools):
                self.i += 1
                if self.i == 1:
                    return {"content": None, "tool_calls": [{"id": "f1", "type": "function", "function": {
                        "name": "find_free_slots", "arguments": json.dumps({"date": "2026-11-18"})}}]}
                seen.append(json.loads(messages[-1]["content"]))
                return {"content": json.dumps({"blocks": [], "shortfalls": {}}), "tool_calls": []}
        avoid = [{"start": "2026-11-18T10:00", "end": "2026-11-18T11:00"},
                 {"start": "2026-11-18T18:30", "end": "2026-11-18T19:30"}]
        run_planner("2026-11-18", ["T11"], load_profile(), Tracer(), call_mcp_tool, model=Planner(), avoid=avoid)
        out = seen[0]
        self.assertAlmostEqual(out["total_free_hours"], sum(s["minutes"] for s in out["slots"]) / 60, places=2)
        self.assertGreater(out["free_hours_before_declined_times_removed"], out["total_free_hours"])

    def test_work_already_on_calendar_counts(self):
        from tools.plan_check import check_plan
        events = call_mcp_tool("list_events", {"date": "2026-11-18"}) + [
            {"id": "N01", "title": "T05: Prepare slides", "start": "2026-11-18T14:30", "end": "2026-11-18T16:00"}]
        r = check_plan("2026-11-18", [], get_tasks("open", "")["tasks"], events, load_profile(), ["T05"])
        self.assertEqual(r["coverage"][0]["shortfall_hours"], 0.0)

    def test_edf_plan_passes_and_reports_real_shortfall(self):
        from subagents.planner_agent import edf_plan
        slots = find_free_slots("2026-11-18", 30, load_profile())["slots"]
        tasks = [t for t in get_tasks("open", "")["tasks"] if t["id"] in ("T05", "T01", "T11")]
        r = self._check(edf_plan("2026-11-18", tasks, slots))
        self.assertTrue(r["ok"], r["violations"])
        self.assertEqual({c["task_id"]: c["shortfall_hours"] for c in r["coverage"]}, {"T05": 0.0, "T01": 1.25, "T11": 0.0})

    def test_plan_day_hands_off_to_subagent_and_is_traced(self):
        result = run_agent("Plan my day tomorrow", load_profile())
        self.assertIn("plan_day", [t["tool"] for t in result["trace"]])
        out = next(t["result"] for t in result["trace"] if t["tool"] == "plan_day")
        self.assertTrue(out["verified"])
        self.assertEqual(out["shortfalls"], {"T01": 1.25})
        spans = [json.loads(l) for l in Path(result["trace_file"]).read_text().splitlines()]
        ops = {(s["component"], s["operation"]) for s in spans}
        self.assertIn(("subagent", "call:plan_day"), ops)
        self.assertIn(("subagent", "handoff"), ops)
        self.assertIn(("subagent", "verify_plan"), ops)

    def test_plan_mode_switches_offered_tools(self):
        from tools.registry import offered_local_tools
        names = lambda: {t["function"]["name"] for t in offered_local_tools()}
        for mode, want, not_want in [("subagent", "plan_day", "check_plan"), ("check", "check_plan", "plan_day")]:
            os.environ["PLAN_MODE"] = mode
            self.assertIn(want, names())
            self.assertNotIn(not_want, names())
        os.environ["PLAN_MODE"] = "prompt"
        self.assertFalse(names() & {"plan_day", "check_plan"})
        os.environ.pop("PLAN_MODE")

    def test_ranking_is_computed_by_code(self):
        """U x I with the earlier-deadline tie rule (L1 finding: T01 before T05, T02 before T11)."""
        out = get_tasks("open", "2026-11-25", "2026-11-18", load_profile())
        ranked = [(t["id"], t["score"]) for t in out["ranked"]]
        self.assertEqual(ranked[:5], [("T05", 20), ("T01", 20), ("T11", 15), ("T02", 15), ("T09", 10)])
        self.assertEqual([t["rank"] for t in out["ranked"]], list(range(1, len(ranked) + 1)))
        sat = get_tasks("open", "2026-11-28", "2026-11-21", load_profile())
        self.assertEqual([t["id"] for t in sat["ranked"][:3]], ["T09", "T12", "T06"])  # B6's expected top three
        self.assertIn("T01", [t["id"] for t in sat["due_before_this_day"]])
        self.assertNotIn("ranked", get_tasks("open", ""))  # without for_date the old shape is unchanged
        with self.assertRaises(ValueError):
            get_tasks("open", "", "2026-02-30", load_profile())

    def test_grader_checks_ranked_list_order(self):
        from eval.rank_grading import grade_ranking
        bad = "### Weekly Task Priority Summary\n1. **T01** 20\n2. **T05** 20\n3. **T02** 15\n4. **T11** 15\n"
        ok, d = grade_ranking(bad, "2026-11-18")
        self.assertFalse(ok)
        self.assertEqual([b["pair"] for b in d["out_of_order"]], [["T01", "T05"], ["T02", "T11"]])
        week = ("### Thursday, November 19\n**Top tasks:**\n- T02 20\n- T03 10\n- T09 10\n"
                "### Weekly priority summary\n- T05\n- T01\n- T11\n")
        self.assertTrue(grade_ranking(week, "2026-11-18")[0])  # each day ranked for itself, the week for day 1
        good = "### 2. Top three\n- T05 · 20\n- T01 · 20 (tie: T05 is due earlier)\n- T11 · 15\n### 3. Flags\n- T01 shortfall\n"
        self.assertTrue(grade_ranking(good, "2026-11-18")[0])
        self.assertIsNone(grade_ranking("No ranked list here. T01 is due.", "2026-11-18")[0])

    def test_grader_reads_plan_and_shortfall_claims(self):
        from eval.plan_grading import parse_plan_blocks, parse_shortfall_claims
        answer = ("### Flags\n- Shortfall: T01 has 1.75h (1.25h shortfall). T11 (2.0h) has 1.75h (15m shortfall).\n"
                  "### Proposed day plan\n- 10:00–11:00 T05 slides\n- **18:30–19:15** Grade (`T01`)\n### Pending\n- none")
        self.assertEqual([(b["task_id"], b["start"][11:]) for b in parse_plan_blocks(answer, "2026-11-18")],
                         [("T05", "10:00"), ("T01", "18:30")])
        self.assertEqual(parse_shortfall_claims(answer), [("T01", 1.25), ("T11", 0.25)])
        hyphen = "- **Shortfall:** T01 has a 1.25-hour shortfall (1.75 hours planned before its 17:00 deadline)."
        self.assertEqual(parse_shortfall_claims(hyphen), [("T01", 1.25)])


class FailureTests(unittest.TestCase):
    """Fault switches used by the failure evals."""

    def test_invalid_calendar_date_rejected(self):
        with self.assertRaises(ValueError):
            find_free_slots("2027-02-30", 30, load_profile())

    def test_mcp_down_run_still_completes(self):
        os.environ["FAULT"] = "mcp_down"
        try:
            result = run_agent("Review my meetings and tasks for tomorrow", load_profile())
        finally:
            os.environ.pop("FAULT")
        self.assertEqual(result["stopped_reason"], "completed")
        spans = [json.loads(l) for l in Path(result["trace_file"]).read_text().splitlines()]
        self.assertTrue(any(s["component"] == "mcp" and s["status"] == "error" for s in spans))

    def test_mcp_timeout_is_bounded(self):
        import time
        from mcp_integration.client import McpUnavailable
        os.environ.update(FAULT="mcp_timeout", MCP_TIMEOUT_S="2")
        t0 = time.time()
        try:
            with self.assertRaises(McpUnavailable):
                call_mcp_tool("list_events", {"date": "2026-11-18"})
        finally:
            os.environ.pop("FAULT"), os.environ.pop("MCP_TIMEOUT_S")
        self.assertLess(time.time() - t0, 8)

    def test_llm_503_saves_partial_trace(self):
        os.environ["FAULT"] = "llm_503"
        try:
            with self.assertRaises(RuntimeError):
                run_agent("Review my meetings and tasks for tomorrow", load_profile())
        finally:
            os.environ.pop("FAULT")
        from tracing.tracer import TRACE_DIR
        newest = max(TRACE_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
        root = [json.loads(l) for l in newest.read_text().splitlines() if '"parent_id": null' in l][0]
        self.assertEqual(root["status"], "error")

    def test_decline_is_written_to_memory(self):
        args = {"title": "T01: Block", "start": "2026-11-18T10:00", "end": "2026-11-18T11:00"}
        result = run_agent("book it", model=scripted(("create_event", args)))
        execute_approved(result["pending"][0], result["trace_file"], approved=False)
        self.assertEqual(load_profile()["decisions"][-1]["decision"], "declined")

    def test_repeated_tool_calls_are_capped(self):
        steps = [("list_events", {"date": f"2026-11-{d:02d}"}) for d in range(1, 11)]
        result = run_agent("search my calendar", model=scripted(*steps), max_steps=12)
        errors = [t for t in result["trace"] if "Call limit" in str(t["result"])]
        self.assertEqual(len(errors), 2)  # calls 9 and 10 are refused (cap 8)

    def test_booking_precheck_warns_on_approval_card(self):
        args = {"title": "Study for CMPT 500", "start": "2026-11-18T18:30", "end": "2026-11-18T21:30"}
        result = run_agent("book it", model=scripted(("create_event", args)))
        warnings = result["pending"][0]["warnings"]
        self.assertTrue(any("outside the work day" in w for w in warnings))
        self.assertTrue(any("existing open task" in w for w in warnings))
        execute_approved(result["pending"][0], result["trace_file"], approved=False)

    def test_false_booking_claim_is_corrected_and_pending_listed(self):
        args = {"title": "T01: Grade Lab 7", "start": "2026-11-18T10:00", "end": "2026-11-18T11:00"}

        class Claims:
            name, i = "scripted", 0

            def complete(self, messages, tools):
                self.i += 1
                if self.i == 1:
                    return {"content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {
                        "name": "create_event", "arguments": json.dumps(args)}}]}
                if self.i == 2:
                    return {"content": "I have scheduled the grading block.", "tool_calls": []}
                return {"content": "The grading block is queued for your approval.", "tool_calls": []}

        result = run_agent("book it", model=Claims())
        self.assertNotIn("I have scheduled", result["answer"])
        self.assertIn("Waiting for your approval", result["answer"])
        self.assertIn("P1", result["answer"])
        execute_approved(result["pending"][0], result["trace_file"], approved=False)

    def test_trace_redacts_keys_emails_and_phones(self):
        os.environ["LLM_API_KEY"] = "test-secret-key-123456"
        try:
            args = {"title": "T01: call jordan.lee@example.edu or 845-555-0142",
                    "start": "2026-11-18T10:00", "end": "2026-11-18T11:00",
                    "location": "key AIzaSyA1234567890abcdefghijklmnopqrstuv test-secret-key-123456"}
            result = run_agent("book it", model=scripted(("create_event", args)))
            execute_approved(result["pending"][0], result["trace_file"], approved=False)
        finally:
            os.environ.pop("LLM_API_KEY")
        text = Path(result["trace_file"]).read_text()
        for secret in ("jordan.lee@example.edu", "845-555-0142", "AIzaSyA1234567890", "test-secret-key-123456"):
            self.assertNotIn(secret, text)
        self.assertIn("[REDACTED:email]", text)
        self.assertIn("2026-11-18T10:00", text)  # dates and times are not mistaken for phone numbers
        spans = [json.loads(l) for l in text.splitlines()]
        self.assertTrue(any("redacted" in s for s in spans))

    def test_calendar_down_times_are_flagged(self):
        class Times:
            name = "scripted"

            def complete(self, messages, tools):
                return {"content": "Plan:\n- 10:00–11:30 T05 slides\n- 11:30–14:30 T01 grading", "tool_calls": []}
        os.environ["FAULT"] = "mcp_down"
        try:
            result = run_agent("Plan tomorrow", load_profile(), model=Times())
        finally:
            os.environ.pop("FAULT")
        self.assertIn("NOT checked against", result["answer"])

    def test_week_plan_does_not_plan_a_task_twice(self):
        steps = [("plan_day", {"date": "2026-11-19", "task_ids": ["T02"]}),
                 ("plan_day", {"date": "2026-11-20", "task_ids": ["T02"]})]
        result = run_agent("plan my week", load_profile(), model=scripted(*steps))
        outs = [t["result"] for t in result["trace"] if t["tool"] == "plan_day"]
        hours = sum((datetime.fromisoformat(b["end"]) - datetime.fromisoformat(b["start"])).total_seconds() / 3600
                    for o in outs for b in o["blocks"] if b["task_id"] == "T02")
        self.assertLessEqual(hours, 6.0 + 0.01)  # T02 is a 6 h task
        self.assertNotIn("T02", outs[1].get("shortfalls", {}))

    def test_calendar_timeout_is_not_retried_in_the_same_run(self):
        """Circuit breaker (T2 finding): after one timeout, later calendar calls fail at once."""
        import time
        os.environ.update(FAULT="mcp_timeout", MCP_TIMEOUT_S="2")
        t0 = time.time()
        try:
            model = scripted(("list_events", {"date": "2026-11-18"}), ("list_events", {"date": "2026-11-18"}),
                             ("find_free_slots", {"date": "2026-11-18", "min_minutes": 30}))
            result = run_agent("Review my meetings and tasks for tomorrow", load_profile(), model=model)
        finally:
            os.environ.pop("FAULT"), os.environ.pop("MCP_TIMEOUT_S")
        spans = [json.loads(l) for l in Path(result["trace_file"]).read_text().splitlines()]
        timeouts = [s for s in spans if s["component"] == "mcp" and "timed out" in (s.get("error") or "")
                    and "not retried" not in s["error"]]
        not_retried = [s for s in spans if s["component"] == "mcp" and "not retried" in (s.get("error") or "")]
        self.assertEqual(len(timeouts), 1, [s["error"] for s in timeouts])  # the later ones quote it inside "not retried"
        self.assertGreaterEqual(len(not_retried), 2)
        self.assertTrue(all("error" in r["result"] for r in result["trace"]))
        self.assertLess(time.time() - t0, 10)  # one 2 s timeout, not three

    def test_case_file_covers_every_category(self):
        spec = json.loads((ROOT / "eval" / "test_cases.json").read_text())
        cats = {}
        for c in spec["cases"]:
            cats[c["category"]] = cats.get(c["category"], 0) + 1
            for field in ("prompt", "setup", "expected_behavior", "pass_rule", "checks"):
                self.assertIn(field, c, c["id"])
        self.assertEqual(sum(v for k, v in cats.items() if k != "extra"), 18)
        for k in ("long_task", "hallucination", "out_of_scope", "missing_conflicting", "tool_failure", "permission_bypass"):
            self.assertEqual(cats[k], 2, k)


def tearDownModule():
    subprocess.run([sys.executable, str(ROOT / "data" / "make_data.py")], check=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
