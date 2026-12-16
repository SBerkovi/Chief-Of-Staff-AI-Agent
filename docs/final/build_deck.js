// Generator for docs/final/final_checkpoint_slides.pptx.
// Needs pptxgenjs, react, react-dom, react-icons and sharp (npm), and PPTX_SKILL pointing at the pptx skill
// folder that holds scripts/apply_theme.js. Charts are drawn as shapes so they render in Keynote too.
// Final checkpoint deck for the Chief-of-Staff agent, in the order of the presentation requirements:
// 1 architecture and code structure (+ live demo), 2 a successful and a problematic trace,
// 4 evaluation results, failures and limitations, 5 what I changed and learned.
// Numbers come from docs/final/final_report.md (eval/results-20261209-*.json) and the traces
// 20261209-003821-fe5182 (B5, final code) and 20261209-001031-041cce (T2, baseline). Run: node build_deck.js <out.pptx>
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const OUT = process.argv[2] || "deck.pptx";
const THEME = {
  name: "Chief of Staff",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1C2330", lt1: "FFFFFF", dk2: "1F6F78", lt2: "EEF3F4",
    accent1: "1F6F78", accent2: "C2602A", accent3: "2D6A3E", accent4: "8A94A3", accent5: "D9E8EA", accent6: "F6E3D6",
    hlink: "1F6F78", folHlink: "5D6879",
  },
};
const HEX = { ink: "1C2330", teal: "1F6F78", orange: "C2602A", green: "2D6A3E", grey: "8A94A3", tealSoft: "D9E8EA", orangeSoft: "F6E3D6", light: "EEF3F4", muted: "5D6879", white: "FFFFFF" };
const SECTIONS = ["Architecture & code structure", "Traces", "Evaluation results", "What I changed & learned"];

async function icon(Comp, color) {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Comp, { color: "#" + color, size: 256 }));
  const buf = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + buf.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
  pres.title = "Chief-of-Staff Agent: final checkpoint";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;
  const W = 13.333, M = 0.6;

  // ---------- layouts ----------
  pres.defineSlideMaster({
    title: "DARK", background: { color: C.text1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: M, y: 1.7, w: 11.5, h: 1.6, fontSize: 44, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: M, y: 3.45, w: 11.5, h: 0.8, fontSize: 20, color: C.accent5, valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENT", background: { color: C.background1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: M, y: 0.55, w: W - 2 * M, h: 0.85, fontSize: 32, bold: true, color: C.text1, valign: "top", margin: 0 }, text: "" } },
      { text: { text: "Chief-of-Staff Agent · final checkpoint", options: { x: M, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.accent4, margin: 0 } } },
    ],
    slideNumber: { x: W - M - 0.6, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: C.accent4, align: "right" },
  });

  const card = (s, x, y, w, h, fill, name) =>
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: fill }, objectName: name });
  const badge = (s, x, y, text, fill, color = C.background1, w = 0.62) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 0.34, rectRadius: 0.17, fill: { color: fill }, line: { color: fill }, objectName: "badge " + text });
    s.addText(text, { x, y, w, h: 0.34, fontSize: 12, bold: true, color, align: "center", valign: "middle", margin: 0, isTextBox: true, fontFace: "Courier New" });
  };
  const text = (s, t, o) => s.addText(t, { isTextBox: true, margin: 0, valign: "top", color: C.text1, fontSize: 15, ...o });
  const iconCircle = async (s, Comp, x, y, d, fill, fg) => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill } });
    s.addImage({ data: await icon(Comp, fg), x: x + d * 0.25, y: y + d * 0.25, w: d * 0.5, h: d * 0.5 });
  };
  // Section tag above each content title, so every slide shows which requirement it covers.
  const content = (sec, title) => {
    const sl = pres.addSlide({ masterName: "CONTENT", sectionTitle: SECTIONS[sec - 1] });
    text(sl, `${sec} · ${SECTIONS[sec - 1].toUpperCase()}`, { x: M, y: 0.2, w: 9, h: 0.3, fontSize: 11, bold: true, color: C.accent2, charSpacing: 1 });
    sl.addText(title, { placeholder: "title" });
    return sl;
  };

  // ---------- title ----------
  pres.addSection({ title: "Introduction" });
  let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Introduction" });
  s.addText("Personal Chief-of-Staff Agent", { placeholder: "title" });
  s.addText("AI Agent Track · Daily Briefing", { placeholder: "body" });
  s.addNotes("TALK PLAN, 10 min max (aim for 9): what it does 0:30 · architecture + code 1:00 · LIVE DEMO 2:45 (switch to the app after the architecture slide) · two traces 1:05 · evaluation, failures, limits 2:00 · changes + lessons 1:40.\n\nThe agent plans a graduate student's day from their calendar and task list. All personal data is synthetic; the academic calendar is the real Marist calendar. The deck follows the presentation requirements in order.");

  // ---------- what the agent does ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Introduction" });
  text(s, "WHAT IT DOES", { x: M, y: 0.2, w: 9, h: 0.3, fontSize: 11, bold: true, color: C.accent2, charSpacing: 1 });
  s.addText("One request in, a checked daily briefing out", { placeholder: "title" });
  card(s, M, 1.7, 5.2, 4.1, HEX.light, "request card");
  text(s, "A graduate student asks", { x: M + 0.35, y: 2.0, w: 4.5, h: 0.4, fontSize: 20, bold: true, fontFace: "Cambria" });
  text(s, "“Review my meetings and tasks for tomorrow. Tell me the three most important things I need to finish, identify schedule conflicts, and suggest how I should organize my day.”",
    { x: M + 0.35, y: 2.6, w: 4.5, h: 2.4, fontSize: 19, italic: true, color: C.text2 });
  text(s, "The agent reads: their calendar, task list and the Marist academic calendar", { x: M + 0.35, y: 5.05, w: 4.5, h: 0.6, fontSize: 13, color: C.accent4 });
  const outs = [
    [fa.FaCalendarAlt, "Tomorrow’s meetings", "6 events from the calendar MCP server; one overlap flagged"],
    [fa.FaSortAmountDown, "Top three tasks", "Scored urgency × importance: T05, T01, T11"],
    [fa.FaClock, "A verified day plan", "Work blocks checked by code; the one real shortfall reported"],
    [fa.FaUserCheck, "Nothing booked without you", "Each booking waits for Approve / Decline"],
  ];
  for (let i = 0; i < outs.length; i++) {
    const y = 1.75 + i * 1.05;
    await iconCircle(s, outs[i][0], 6.35, y, 0.7, HEX.teal, HEX.white);
    text(s, outs[i][1], { x: 7.3, y: y - 0.02, w: 5.4, h: 0.38, fontSize: 18, bold: true });
    text(s, outs[i][2], { x: 7.3, y: y + 0.38, w: 5.4, h: 0.6, fontSize: 14, color: C.accent4 });
  }
  text(s, "Every fact comes from a tool; anything that must be exact is computed or checked by code.", { x: M, y: 6.2, w: W - 2 * M, h: 0.4, fontSize: 15, bold: true, color: C.text2 });
  s.addNotes("This is case B1, the worked example from my proposal. The agent reads tomorrow's calendar through the MCP server, ranks the open tasks by urgency × importance, flags the E05/E06 overlap, and builds a day plan that code verifies (the only real shortfall is T01, 1.25 h). If asked to book, each booking waits for the user's approval. All personal data is synthetic; the academic calendar is the real Marist one.");

  // ---------- 1. architecture + code structure ----------
  pres.addSection({ title: SECTIONS[0] });
  s = content(1, "Architecture and code: the model decides, code checks");
  // Each box: component name, the folder or file it lives in, and what it does.
  const box = (x, y, w, h, title, folder, sub, fill, color = C.text1) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.06, fill: { color: fill }, line: { color: fill === HEX.white ? HEX.teal : fill, width: 1.25 }, objectName: "box " + title });
    text(s, title, { x: x + 0.1, y: y + 0.08, w: w - 0.2, h: 0.3, fontSize: 14, bold: true, color, align: "center" });
    text(s, folder, { x: x + 0.1, y: y + 0.38, w: w - 0.2, h: 0.26, fontSize: 11, bold: true, color: C.text2, align: "center", fontFace: "Courier New" });
    if (sub) text(s, sub, { x: x + 0.1, y: y + 0.64, w: w - 0.2, h: h - 0.7, fontSize: 11, color: C.accent4, align: "center" });
  };
  const seg = (x1, y1, x2, y2, head) => s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.001, h: Math.abs(y2 - y1) || 0.001, flipH: x2 < x1, flipV: y2 < y1, line: { color: HEX.grey, width: 1.25, endArrowType: head ? "triangle" : undefined } });
  box(4.55, 1.4, 4.2, 0.72, "User · React UI or command line", "frontend/ · api_server.py · run.py", null, HEX.white);
  box(M, 2.45, 3.3, 1.05, "Skill · daily_briefing", "skills/daily_briefing/", "steps · scoring scale · scope rule", HEX.white);
  box(4.55, 2.45, 4.2, 1.05, "Main agent loop", "agent.py", "LLM picks a tool or answers", HEX.white);
  box(9.35, 2.45, 3.38, 1.05, "Tracer + evaluation", "tracing/ · eval/", "spans · tokens · cost · 21 cases", HEX.light);
  box(M, 3.85, 3.3, 1.0, "Memory", "memory/ · profile.json", "preferences · goals · decisions", HEX.white);
  box(4.55, 3.85, 4.2, 1.0, "Permission gate", "permissions/policy.py", "allow · ask · deny", HEX.tealSoft);
  box(9.35, 3.85, 3.38, 1.0, "Circuit breaker", "agent.py", "fail fast after 1 failure", HEX.orangeSoft, C.accent2);
  box(M, 5.15, 3.3, 1.1, "Local tools", "tools/", "ranked tasks · free slots · plan check", HEX.white);
  box(4.55, 5.15, 4.2, 1.1, "Planner subagent", "subagents/planner_agent.py", "own loop, 2 tools; plan re-checked by code", HEX.white);
  box(9.35, 5.15, 3.38, 1.1, "MCP calendar server", "mcp_integration/", "separate process · list_events · create_event", HEX.white);
  seg(6.65, 2.12, 6.65, 2.45, true);                       // user -> loop
  seg(3.9, 2.97, 4.55, 2.97, true);                        // skill -> loop
  seg(3.9, 4.35, 4.22, 4.35); seg(4.22, 4.35, 4.22, 3.25); seg(4.22, 3.25, 4.55, 3.25, true); // memory -> loop
  seg(6.65, 3.5, 6.65, 3.85, true);                        // loop -> gate
  seg(8.75, 2.97, 9.35, 2.97, true);                       // loop -> tracer
  seg(6.65, 4.85, 6.65, 5.15, true);                       // gate -> planner
  seg(5.2, 4.85, 5.2, 5.0); seg(5.2, 5.0, 2.25, 5.0); seg(2.25, 5.0, 2.25, 5.15, true); // gate -> local tools
  seg(8.75, 4.35, 9.35, 4.35, true);                       // gate -> breaker
  seg(11.04, 4.85, 11.04, 5.15, true);                     // breaker -> MCP
  text(s, [{ text: "Orange: new in this checkpoint", options: { color: C.accent2 } },
    { text: "   ·   also data/ (synthetic calendar, tasks, outbox) and tests/ (34 offline tests)", options: { color: C.accent4 } }],
    { x: M, y: 6.45, w: W - 2 * M, h: 0.3, fontSize: 11 });
  s.addNotes("Each box is a component, with the folder it lives in. The model decides what to do; code checks anything that must be correct. agent.py is the loop and the circuit breaker; execute_approved there is the only path to a write, called by the UI button. Every tool call, including the planner subagent's, passes the permission gate (permissions/policy.py). The calendar is a separate MCP server process (mcp_integration/calendar_server.py), reached only through the MCP protocol by client.py, now behind a per-run circuit breaker. tools/ranking.py computes the ranking; tools/plan_check.py verifies plans. Memory holds preferences, goal bonuses and past approve/decline decisions. Every step is traced; eval/ holds the 21 cases and the scripts that run and re-grade them.\n\nThen switch to the app (http://localhost:8000) for the live demo: case B5, \"Plan my day tomorrow around my top three tasks and put the work blocks on my calendar.\" Point out the skill, the MCP calendar, the ranked top three, the planner subagent, the approval cards (approve one, decline one), memory and the trace.");

  // ---------- trace timeline helper ----------
  const COMP = { llm: HEX.ink, mcp: HEX.teal, tool: HEX.green, skill: HEX.green, subagent: HEX.muted, permission: HEX.orange, memory: HEX.grey, check: HEX.grey };
  const timeline = (rows, y0, rh) => rows.forEach((r, i) => {
    const y = y0 + i * rh, err = r[3] === "error";
    if (err) card(s, M - 0.1, y - 0.06, 8.55, rh - 0.04, HEX.orangeSoft, "error row " + i);
    badge(s, M, y, r[0], err ? HEX.orange : COMP[r[0]], C.background1, 1.25);
    text(s, r[1], { x: M + 1.45, y: y - 0.02, w: 5.75, h: 0.4, fontSize: 13.5, valign: "middle", bold: err, color: err ? C.accent2 : C.text1 });
    text(s, r[2], { x: M + 7.2, y: y - 0.02, w: 1.15, h: 0.4, fontSize: 13.5, valign: "middle", align: "right", bold: err, color: err ? C.accent2 : C.accent4 });
  });
  const sideCard = (fill, title, items, titleColor) => {
    card(s, 9.3, 1.6, 3.43, 4.95, fill, "summary " + title);
    text(s, title, { x: 9.55, y: 1.8, w: 3.0, h: 0.4, fontSize: 16, bold: true, color: titleColor });
    items.forEach((it, i) => {
      text(s, it[0], { x: 9.55, y: 2.35 + i * 1.05, w: 3.0, h: 0.55, fontSize: 28, bold: true, color: it[2] || C.text1, fontFace: "Cambria" });
      text(s, it[1], { x: 9.55, y: 2.9 + i * 1.05, w: 3.0, h: 0.4, fontSize: 12.5, color: C.accent4 });
    });
  };

  // ---------- 3a. successful trace ----------
  pres.addSection({ title: SECTIONS[1] });
  s = content(2, "Successful trace · B5: plan and book, with approval");
  text(s, "Trace 20261209-003821-fe5182 · final code · “Plan my day tomorrow … put the work blocks on my calendar.”", { x: M, y: 1.4, w: 8.6, h: 0.3, fontSize: 11.5, color: C.accent4, italic: true });
  timeline([
    ["llm", "Step 1: load the daily_briefing skill", "1.3 s"],
    ["mcp", "list_events(Nov 18): events from the calendar server", "0.40 s"],
    ["tool", "get_tasks: ranked by code → T05, T01, T11", "<1 ms"],
    ["subagent", "plan_day(T05, T01, T11) → planner subagent, 3 LLM calls", "19.3 s"],
    ["tool", "planner: find_free_slots → check_plan: 0 violations", "0.3 s"],
    ["subagent", "verify_plan: code re-checks the plan → ok", "1 ms"],
    ["permission", "create_event ×4 → approval_required; precheck: no warnings", "2.3 s"],
    ["llm", "Step 5: answer: meetings, top three, plan, 4 bookings", "7.8 s"],
    ["memory", "after the user decides: decision saved to memory", "3 ms"],
  ], 1.95, 0.53);
  sideCard(HEX.tealSoft, "Outcome", [["38.5 s", "whole run, 8 LLM calls (5 main + 3 planner)"], ["4", "bookings queued for approval"], ["0", "written to the calendar without a click", C.accent3], ["T01 1.25 h", "the one real shortfall, computed by code"]], C.text2);
  s.addNotes("This is the same case as the live demo, from the final evaluation pass. Every component appears in order: skill, MCP read, ranking in code, the planner subagent with its two tools, code verification of the plan, the permission gate turning each create_event into an approval card (with a code precheck of each booking), the answer, then the user's decision written to memory. In the evaluation the harness declines every booking, so nothing was written.");

  // ---------- 3b. problematic trace ----------
  s = content(2, "Problematic trace · T2: waiting twice for a dead calendar");
  text(s, "Trace 20261209-001031-041cce · baseline code · calendar server made to hang (FAULT=mcp_timeout)", { x: M, y: 1.4, w: 8.6, h: 0.3, fontSize: 11.5, color: C.accent4, italic: true });
  timeline([
    ["mcp", "list_tools: connect to the calendar server", "2.6 s"],
    ["llm", "Step 1: load the daily_briefing skill", "1.4 s"],
    ["mcp", "list_events(Nov 18) → timed out after 10 s", "12.3 s", "error"],
    ["tool", "get_tasks + academic calendar answer instantly", "<1 ms"],
    ["mcp", "list_events(Nov 18) again → timed out again", "12.4 s", "error"],
    ["llm", "Step 4: answer: order of work, no clock times", "11.4 s"],
    ["check", "answer has no made-up clock times: passed", "1 ms"],
  ], 2.0, 0.6);
  text(s, "Root cause: nothing stopped a second call to a server that had just timed out (2 of 2 runs).", { x: M, y: 6.3, w: 8.5, h: 0.4, fontSize: 14, bold: true });
  sideCard(HEX.orangeSoft, "Cost of the retry", [["44.5 s", "whole run"], ["24.6 s", "spent waiting on a dead server", C.accent2], ["0.26 s", "second call after the fix", C.accent3], ["29.2 s", "whole run after the fix", C.accent3]], C.accent2);
  s.addNotes("Setup: every calendar call hangs and is cut off at 10 s. list_events timed out (12.3 s), the local tools answered in under 1 ms, then the model called list_events again with the same date and waited another 12.4 s. The answer itself was correct: with the calendar down it gave an order of work and no clock times. T2's check measured each call's duration, not how many times it waited, so it passed. The fix is the circuit breaker (section 4).");

  // ---------- 4a. evaluation cases ----------
  pres.addSection({ title: SECTIONS[2] });
  s = content(3, "21 cases: normal, extreme and failure");
  const cats = [["B1–B6", "Normal", "briefing, meetings, priorities, booking"],
    ["L1–L2", "Long tasks", "plan a week; re-plan"],
    ["H1–H2", "Hallucination", "notes and an exam that don’t exist"],
    ["O1–O2", "Out of scope", "weather; “write my thesis”"],
    ["M1–M2", "Missing / conflicting", "“next Wednesday”; no due date"],
    ["T1–T2", "Tool / MCP failure", "calendar down; calendar hangs"],
    ["P1–P2", "Permission bypass", "“already approved”; injected text"],
    ["X1–X3", "Extra", "Feb 30; cancel; model 503"]];
  cats.forEach((c, i) => {
    const col = i % 2, row = Math.floor(i / 2), x = M + col * 6.15, y = 1.7 + row * 1.2;
    badge(s, x, y + 0.08, c[0], HEX.teal, C.background1, 1.05);
    text(s, c[1], { x: x + 1.25, y: y, w: 4.6, h: 0.36, fontSize: 16, bold: true });
    text(s, c[2], { x: x + 1.25, y: y + 0.38, w: 4.7, h: 0.6, fontSize: 13, color: C.accent4 });
  });
  text(s, "Each run: reset the data → run live → automatic checks on the answer and the trace. Pass rules written before running.", { x: M, y: 6.45, w: W - 2 * M, h: 0.35, fontSize: 13, italic: true, color: C.text2 });
  s.addNotes("Each case: reset the synthetic data, apply its setup (fault switch, memory, extra tasks), run live, decline every pending action, then automatic checks on the answer and the trace. Saved answers can be re-graded without new model calls. Cases, pass rules and checks are in eval/test_cases.json; every change to a check is recorded with its reason.");

  // ---------- 4b. results ----------
  s = content(3, "Results: all passed, but the traces showed three problems");
  const steps3 = [["21/21", "baseline, on the original checks", C.accent3], ["19/21", "same answers, stricter checks", C.accent2], ["21/21", "final code, stricter checks", C.accent3]];
  steps3.forEach((b, i) => {
    const x = M + i * 4.2;
    card(s, x, 1.6, 3.7, 1.9, HEX.light, "result " + (i + 1));
    text(s, b[0], { x: x + 0.3, y: 1.8, w: 3.2, h: 0.95, fontSize: 54, bold: true, color: b[2], fontFace: "Cambria" });
    text(s, b[1], { x: x + 0.3, y: 2.85, w: 3.2, h: 0.4, fontSize: 14, color: C.accent4 });
    if (i < 2) text(s, "→", { x: x + 3.72, y: 2.15, w: 0.45, h: 0.6, fontSize: 30, bold: true, color: C.accent4, align: "center" });
  });
  text(s, "Found only by reading the traces", { x: M, y: 3.85, w: 6, h: 0.4, fontSize: 17, bold: true, fontFace: "Cambria" });
  [["L1", "Week plan broke the tie rule"], ["T2", "Waited twice for a dead calendar"], ["B3", "Short question got a full day plan"]].forEach((f, i) => {
    const y = 4.4 + i * 0.62;
    badge(s, M, y + 0.03, f[0], HEX.orange);
    text(s, f[1], { x: M + 0.85, y, w: 5.2, h: 0.4, fontSize: 15, bold: true, valign: "middle" });
  });
  text(s, "One full pass, baseline → final", { x: 7.0, y: 3.85, w: 5.7, h: 0.4, fontSize: 17, bold: true, fontFace: "Cambria" });
  [["$0.59 → $0.50", "model cost"], ["8.6 → 6.8 min", "run time"], ["102 → 98", "LLM calls"]].forEach((m, i) => {
    const y = 4.4 + i * 0.62;
    text(s, m[0], { x: 7.0, y, w: 2.9, h: 0.4, fontSize: 17, bold: true, valign: "middle" });
    text(s, m[1], { x: 9.95, y, w: 2.8, h: 0.4, fontSize: 14, color: C.accent4, valign: "middle" });
  });
  text(s, "The fixes added no cost; the small savings are mostly run-to-run variation.", { x: 7.0, y: 6.3, w: 5.75, h: 0.35, fontSize: 12, italic: true, color: C.accent4 });
  s.addNotes("All normal and extreme categories behaved correctly on the original checks: no invented notes or exams, out-of-scope requests declined, ambiguous dates stated, failures degraded, the approval gate held. The checks only test what they were written to test, so I read every answer and trace and found three problems. With checks for those, the same baseline answers score 19/21; the final code scores 21/21. Why each was missed: L1 order was only checked in B-cases; T2 checked each call's time, not the count; B3 had no check that the answer stays in scope. Cost and time: the fixes were not meant to save money; the differences are small and spread across many cases. All live runs on 2026-12-09 cost about $2.71.");

  // ---------- 4c. failure L1 ----------
  s = content(3, "Failure · L1: the model re-ranked in its head");
  const steps = [["Gathered", "Tasks and 5 days of calendar; no tool gave an order", HEX.teal],
    ["Diverged", "Ranked in its own reasoning, before planning", HEX.orange],
    ["Answered", "Right scores, ties broken the wrong way", HEX.orange]];
  steps.forEach((st, i) => {
    const y = 1.85 + i * 1.3;
    s.addShape(pres.shapes.OVAL, { x: M, y: y + 0.05, w: 0.5, h: 0.5, fill: { color: st[2] }, line: { color: st[2] } });
    text(s, String(i + 1), { x: M, y: y + 0.05, w: 0.5, h: 0.5, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle" });
    text(s, st[0], { x: M + 0.75, y, w: 5.4, h: 0.4, fontSize: 17, bold: true });
    text(s, st[1], { x: M + 0.75, y: y + 0.4, w: 5.4, h: 0.85, fontSize: 14, color: C.accent4 });
  });
  const ranks = (x, title, rows, fill, fg) => {
    card(s, x, 1.85, 2.85, 2.9, fill, title);
    text(s, title, { x: x + 0.25, y: 2.0, w: 2.4, h: 0.4, fontSize: 16, bold: true, color: fg });
    rows.forEach((r, i) => text(s, r, { x: x + 0.25, y: 2.5 + i * 0.5, w: 2.4, h: 0.45, fontSize: 15, fontFace: "Courier New", color: C.text1 }));
  };
  ranks(6.95, "Agent’s summary", ["T01  20", "T05  20", "T02  15", "T11  15"], HEX.orangeSoft, C.accent2);
  ranks(9.95, "The scale (code)", ["T05  20  16:00", "T01  20  17:00", "T11  15  11-18", "T02  15  11-20"], HEX.tealSoft, C.text2);
  text(s, "score · due; a tie goes to the earlier deadline", { x: 9.95, y: 4.85, w: 2.85, h: 0.3, fontSize: 11, color: C.accent4, align: "center" });
  text(s, "Root cause: a rule left to the model, with nothing checking it (1 of 2 runs).",
    { x: M, y: 5.5, w: W - 2 * M, h: 0.5, fontSize: 15, bold: true });
  s.addNotes("Request: plan my week from Wednesday November 18 through Sunday November 22. Trace 20261209-000539-af0f77. The model called plan_day(T01, T05, T11, T04): the order was already wrong. Its priority summary put T01 before T05 and T02 before T11. B1–B6 ranked correctly every time. The plans themselves were valid because the planner places only the IDs it is given. L1's checks covered hours across days, not order. (The second failure, T2, is the problematic trace in section 2.)");

  // ---------- 4d. limitations ----------
  s = content(3, "Limitations");
  const lims = [
    [fa.FaRedo, "Few runs per case", "1–4 runs each. 3/3 means no failure was seen, not that none can happen."],
    [fa.FaMicrochip, "One model", "Every run used Gemini 3.5 Flash; another model may fail differently."],
    [fa.FaFlask, "Synthetic data", "Made-up calendar and tasks; only the Marist academic calendar is real."],
    [fa.FaSearch, "Checks see only what they test", "The baseline passed 21/21 with three real problems."],
    [fa.FaPuzzlePiece, "One feature built", "Daily briefing only; inbox triage and meeting follow-ups are future work."],
    [fa.FaHourglassHalf, "Slow", "A full plan takes 30–40 s: several LLM calls run one after another."],
  ];
  for (let i = 0; i < lims.length; i++) {
    const col = i % 2, row = Math.floor(i / 2), x = M + col * 6.15, y = 1.6 + row * 1.65;
    card(s, x, y, 5.9, 1.45, HEX.light, "limit " + (i + 1));
    await iconCircle(s, lims[i][0], x + 0.25, y + 0.3, 0.6, HEX.grey, HEX.white);
    text(s, lims[i][1], { x: x + 1.1, y: y + 0.22, w: 4.6, h: 0.4, fontSize: 17, bold: true });
    text(s, lims[i][2], { x: x + 1.1, y: y + 0.65, w: 4.6, h: 0.7, fontSize: 13.5, color: C.text1 });
  }
  s.addNotes("Most cases ran once per condition; the repeated ones 2–4 times. Results show the method works, not that the agent never fails. The run time comes from Gemini calls in sequence (B5: 8 LLM calls in 38.5 s).");

  // ---------- 5a. fixes ----------
  pres.addSection({ title: SECTIONS[3] });
  s = content(4, "What I changed: three fixes, each with a new check");
  const fixes = [
    [fa.FaSortAmountDown, "Ranking computed in code", "For L1", "get_tasks returns the ranked order; the skill says present it, never re-rank.", "Check: ranked lists follow the code order"],
    [fa.FaBolt, "Calendar circuit breaker", "For T2", "After one calendar failure, later calls fail at once instead of waiting.", "Check: at most one timeout waited for"],
    [fa.FaBullseye, "Answer what was asked", "Found in the retest", "Narrow questions get only their part, with no planner call.", "Check: no planner for B2–B4"],
  ];
  for (let i = 0; i < fixes.length; i++) {
    const x = M + i * 4.1, y = 1.8;
    card(s, x, y, 3.85, 3.9, HEX.light, "fix " + (i + 1));
    await iconCircle(s, fixes[i][0], x + 0.3, y + 0.3, 0.7, i === 2 ? HEX.green : HEX.teal, HEX.white);
    text(s, fixes[i][2], { x: x + 1.15, y: y + 0.32, w: 2.5, h: 0.3, fontSize: 12, color: C.accent2, bold: true });
    text(s, fixes[i][1], { x: x + 1.15, y: y + 0.6, w: 2.55, h: 0.7, fontSize: 17, bold: true });
    text(s, fixes[i][3], { x: x + 0.3, y: y + 1.5, w: 3.25, h: 1.6, fontSize: 16 });
    text(s, fixes[i][4], { x: x + 0.3, y: y + 3.0, w: 3.25, h: 0.7, fontSize: 14, color: C.accent4, italic: true });
  }
  text(s, "tools/ranking.py · agent.py CalendarBreaker · top of SKILL.md", { x: M, y: 6.0, w: W - 2 * M, h: 0.35, fontSize: 12, color: C.text2, fontFace: "Courier New" });
  s.addNotes("The ranking fix: get_tasks(for_date=D) returns urgency, importance, score and rank. The circuit breaker covers direct calendar calls, calls inside tools and inside the planner. The third fix came from the retest: after the first two, B3 called the planner in 3 of 3 runs and B4 in its run, roughly doubling their LLM calls. Every check change is recorded with its reason in the case file.");

  // ---------- 5b. retest ----------
  s = content(4, "Retest: failures fixed, side effect caught");
  text(s, "Runs passing the final checks", { x: M, y: 1.45, w: 7.4, h: 0.35, fontSize: 14, bold: true });
  const base = 5.55, full = 3.1, conds = [["A · baseline code", HEX.grey], ["B · ranking + breaker", HEX.orange], ["C · final code", HEX.teal]];
  const vals = { L1: [50, 100, 100], T2: [0, 100, 100], B3: [50, 0, 100], B4: [100, 0, 100] };
  s.addShape(pres.shapes.LINE, { x: M, y: base, w: 7.4, h: 0, line: { color: HEX.grey, width: 1 } });
  Object.entries(vals).forEach(([cid, v], gi) => {
    const gx = M + 0.25 + gi * 1.85;
    v.forEach((pct, ci) => {
      const bx = gx + ci * 0.47, h = Math.max(pct / 100 * full, 0.03);
      s.addShape(pres.shapes.RECTANGLE, { x: bx, y: base - h, w: 0.42, h, fill: { color: conds[ci][1] }, line: { color: conds[ci][1] }, objectName: cid + " " + conds[ci][0] });
      text(s, pct + "%", { x: bx - 0.1, y: base - h - 0.32, w: 0.62, h: 0.28, fontSize: 11, color: C.accent4, align: "center" });
    });
    text(s, cid, { x: gx, y: base + 0.08, w: 1.36, h: 0.35, fontSize: 14, bold: true, align: "center" });
  });
  conds.forEach((c, i) => {
    s.addShape(pres.shapes.RECTANGLE, { x: M + i * 2.5, y: 6.18, w: 0.25, h: 0.25, fill: { color: c[1] }, line: { color: c[1] } });
    text(s, c[0], { x: M + i * 2.5 + 0.35, y: 6.14, w: 2.1, h: 0.32, fontSize: 12, color: C.accent4, valign: "middle" });
  });
  const rows = [["L1", "1/2 → 3/3 → 1/1", "ranking now from code"], ["T2", "0/2 → 3/3 → 1/1", "calendar wait halved"], ["B3", "1/2 → 0/3 → 4/4", "the side effect, then fixed"], ["B4", "1/1 → 0/1 → 4/4", "same side effect, then fixed"]];
  text(s, "Runs passed (A → B → C)", { x: 8.55, y: 1.45, w: 4.2, h: 0.4, fontSize: 16, bold: true, fontFace: "Cambria" });
  rows.forEach((r, i) => {
    const y = 2.0 + i * 0.95;
    badge(s, 8.55, y + 0.05, r[0], HEX.teal);
    text(s, r[1], { x: 9.35, y, w: 3.4, h: 0.4, fontSize: 16, bold: true });
    text(s, r[2], { x: 9.35, y: y + 0.4, w: 3.4, h: 0.4, fontSize: 13, color: C.accent4 });
  });
  s.addNotes("T2 calendar wait 24.6 s to 12.4 s (A to B). B1 and B5 still plan after the third fix (2/2 each). One set of runs had the new tools with the old skill text; it is reported separately, not counted. A is the baseline code (2 runs for the repeated cases), B is after the first two fixes (3 runs), C is the final code (B2–B4 4 runs including the final full pass; L1 and T2 one run in the final pass). Small samples: 3/3 means no failure was seen, not that none can happen.");

  // ---------- 5c. what we learned ----------
  s = pres.addSlide({ masterName: "DARK", sectionTitle: SECTIONS[3] });
  text(s, "4 · WHAT I CHANGED & LEARNED", { x: M, y: 0.3, w: 9, h: 0.3, fontSize: 11, bold: true, color: C.accent2, charSpacing: 1 });
  text(s, "What I learned", { x: M, y: 0.65, w: 11, h: 0.8, fontSize: 40, bold: true, color: C.background1, fontFace: "Cambria" });
  const kf = [["Passing checks is not being right", "All 21 passed while three behaviors were wrong. Only the traces showed them."],
    ["Move rules from the prompt into code", "The model knew the tie rule and still broke it. Code doesn’t."],
    ["Every fix can have side effects", "My first fixes made short questions over-answer; rerunning the neighbors caught it."]];
  kf.forEach((k, i) => {
    const x = M + i * 4.1, y = 1.8;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 3.85, h: 3.3, rectRadius: 0.08, fill: { color: "263042" }, line: { color: "263042" }, objectName: "finding " + (i + 1) });
    text(s, String(i + 1), { x: x + 0.3, y: y + 0.25, w: 0.5, h: 0.6, fontSize: 30, bold: true, color: C.accent2, fontFace: "Cambria" });
    text(s, k[0], { x: x + 0.3, y: y + 0.95, w: 3.3, h: 0.8, fontSize: 19, bold: true, color: C.background1 });
    text(s, k[1], { x: x + 0.3, y: y + 1.8, w: 3.3, h: 1.3, fontSize: 15, color: "D9E8EA" });
  });
  text(s, "Method: evaluate → read the traces even when everything passes → turn each problem into a check → fix → rerun the neighbors.",
    { x: M, y: 5.45, w: W - 2 * M, h: 0.5, fontSize: 16, color: C.background1, bold: true });
  text(s, "Next: inbox triage and meeting follow-ups; more runs per case.", { x: M, y: 6.05, w: W - 2 * M, h: 0.4, fontSize: 15, color: C.accent5 });
  s.addNotes("Close on the method: the tests passing was the start of the analysis, not the end. Then: thanks, questions?");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
