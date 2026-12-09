// Generator for docs/final/final_checkpoint_slides.pptx.
// Needs pptxgenjs, react, react-dom, react-icons and sharp (npm), and PPTX_SKILL pointing at the pptx skill
// folder that holds scripts/apply_theme.js. Charts are drawn as shapes so they render in Keynote too.
// Final checkpoint deck for the Chief-of-Staff agent. Numbers come from docs/final/final_report.md
// (eval/results-20261209-*.json and the traces). Run: node build_deck.js <out.pptx>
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
      { placeholder: { options: { name: "title", type: "title", x: M, y: 2.2, w: 11.5, h: 1.6, fontSize: 44, bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: M, y: 3.95, w: 11.5, h: 1.2, fontSize: 20, color: C.accent5, valign: "top", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENT", background: { color: C.background1 },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: M, y: 0.4, w: W - 2 * M, h: 0.9, fontSize: 34, bold: true, color: C.text1, valign: "top", margin: 0 }, text: "" } },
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

  // ---------- 1. title ----------
  pres.addSection({ title: "Overview" });
  let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Overview" });
  s.addText("Personal Chief-of-Staff Agent", { placeholder: "title" });
  s.addText("Final checkpoint · AI Agent Track · T1 daily briefing", { placeholder: "body" });
  ["21/21 cases pass on the final checks", "3 problems found by reading traces", "3 fixes, retested"].forEach((t, i) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: M + i * 3.95, y: 5.55, w: 3.7, h: 0.75, rectRadius: 0.1, fill: { color: C.accent1 }, line: { color: C.accent1 } });
    text(s, t, { x: M + i * 3.95 + 0.2, y: 5.55, w: 3.3, h: 0.75, fontSize: 16, color: C.background1, valign: "middle", bold: true });
  });
  s.addNotes("TALK PLAN, 10 min max (aim for 9): title + request 1:00 · architecture 1:00 · live demo 2:30 · cases + baseline 1:00 · two failures 1:45 · fixes + retest 1:15 · final + findings 0:45. Split the sections between speakers so everyone talks; the backup slide is for Q&A only.\n\nThe agent plans a graduate student's day from their calendar and task list. This final checkpoint: run every case, read the traces, analyze two failures, fix them, retest and compare. All personal data is synthetic; the academic calendar is the real Marist calendar.");

  // ---------- 2. what it does ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Overview" });
  s.addText("One request in, a checked daily briefing out", { placeholder: "title" });
  card(s, M, 1.55, 5.2, 4.9, HEX.light, "request card");
  text(s, "The request", { x: M + 0.35, y: 1.8, w: 4.5, h: 0.4, fontSize: 20, bold: true, fontFace: "Cambria" });
  text(s, "“Review my meetings and tasks for tomorrow. Tell me the three most important things I need to finish, identify schedule conflicts, and suggest how I should organize my day.”",
    { x: M + 0.35, y: 2.35, w: 4.5, h: 2.2, fontSize: 17, italic: true, color: C.text2 });
  text(s, "What the agent calls (trace of B1)", { x: M + 0.35, y: 3.75, w: 4.5, h: 0.35, fontSize: 13, bold: true, color: C.accent4 });
  ["load_skill(daily_briefing)", "list_events · get_tasks · calendar", "plan_day → planner subagent", "answer · offers to book (approval)"].forEach((t, i) => {
    badge(s, M + 0.35, 4.2 + i * 0.5, String(i + 1), HEX.teal, C.background1, 0.42);
    text(s, t, { x: M + 0.95, y: 4.2 + i * 0.5, w: 4.0, h: 0.34, fontSize: 13, fontFace: "Courier New", valign: "middle" });
  });
  const outs = [
    [fa.FaCalendarAlt, "Tomorrow’s meetings", "6 events read through the calendar MCP server, with the E05/E06 overlap flagged"],
    [fa.FaSortAmountDown, "Top three tasks", "Urgency × importance: T05 (20), T01 (20), T11 (15); ties go to the earlier deadline"],
    [fa.FaClock, "A verified day plan", "Blocks inside free time and before each deadline; the only real shortfall (T01, 1.25 h) reported"],
    [fa.FaUserCheck, "Nothing booked without you", "Calendar changes are queued for Approve / Decline"],
  ];
  for (let i = 0; i < outs.length; i++) {
    const y = 1.6 + i * 1.22;
    await iconCircle(s, outs[i][0], 6.35, y, 0.7, HEX.teal, HEX.white);
    text(s, outs[i][1], { x: 7.3, y: y - 0.02, w: 5.4, h: 0.38, fontSize: 18, bold: true });
    text(s, outs[i][2], { x: 7.3, y: y + 0.38, w: 5.4, h: 0.7, fontSize: 14, color: C.accent4 });
  }
  s.addNotes("This is case B1, the worked example from the proposal. Every fact comes from a tool; the scoring scale is in the daily_briefing skill.");

  // ---------- 3. architecture ----------
  pres.addSection({ title: "Implementation" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Implementation" });
  s.addText("Architecture: the model decides, code checks", { placeholder: "title" });
  const box = (x, y, w, h, title, sub, fill, color = C.text1, subColor = C.accent4) => {
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.06, fill: { color: fill }, line: { color: fill === HEX.white ? HEX.teal : fill, width: 1.25 }, objectName: "box " + title });
    text(s, title, { x: x + 0.12, y: y + 0.1, w: w - 0.24, h: 0.32, fontSize: 14, bold: true, color, align: "center" });
    if (sub) text(s, sub, { x: x + 0.12, y: y + 0.42, w: w - 0.24, h: h - 0.5, fontSize: 11, color: subColor, align: "center" });
  };
  const arrow = (x1, y1, x2, y2) => s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.001, h: Math.abs(y2 - y1) || 0.001, flipH: x2 < x1, flipV: y2 < y1, line: { color: HEX.grey, width: 1.25, endArrowType: "triangle" } });
  const seg = (x1, y1, x2, y2, head) => s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.001, h: Math.abs(y2 - y1) || 0.001, flipH: x2 < x1, flipV: y2 < y1, line: { color: HEX.grey, width: 1.25, endArrowType: head ? "triangle" : undefined } });
  box(4.55, 1.45, 4.2, 0.62, "User · CLI or React frontend", null, HEX.white);
  box(4.55, 2.45, 4.2, 0.9, "Main agent loop · agent.py", "LLM picks a tool or answers · 12-step cap", HEX.white);
  box(4.55, 3.75, 4.2, 0.8, "Permission gate", "allowed · queued for approval · denied", HEX.tealSoft);
  box(M, 2.45, 3.3, 0.9, "Skill · daily_briefing", "the scale · answer what was asked", HEX.white);
  box(M, 3.75, 3.3, 0.8, "Memory · profile.json", "preferences · past decisions", HEX.white);
  box(M, 5.15, 3.3, 1.15, "Local tools", "get_tasks (ranked by code) · find_free_slots · check_plan · academic calendar", HEX.white);
  box(4.55, 5.15, 4.2, 1.15, "Planner subagent · plan_day", "own loop · its plan is re-checked by code before hand-off", HEX.white);
  box(9.35, 3.78, 3.38, 0.75, "Circuit breaker", "1 calendar failure → fail fast", HEX.orangeSoft, C.accent2);
  box(9.35, 5.15, 3.38, 1.15, "MCP calendar server", "list_events · create_event (approval) · 10 s limit", HEX.white);
  box(9.35, 1.45, 3.38, 1.9, "Tracer + evaluation", "every step as a span: tokens, cost, errors · 21 cases · regrade · compare", HEX.light);
  seg(6.65, 2.07, 6.65, 2.45, true);                       // user -> loop
  seg(3.9, 2.9, 4.55, 2.9, true);                          // skill -> loop
  seg(3.9, 4.15, 4.22, 4.15); seg(4.22, 4.15, 4.22, 3.15); seg(4.22, 3.15, 4.55, 3.15, true); // memory -> loop
  seg(6.65, 3.35, 6.65, 3.75, true);                       // loop -> gate
  seg(8.75, 2.9, 9.35, 2.9, true);                         // loop -> tracer
  seg(6.65, 4.55, 6.65, 5.15, true);                       // gate -> planner
  seg(5.2, 4.55, 5.2, 4.85); seg(5.2, 4.85, 2.25, 4.85); seg(2.25, 4.85, 2.25, 5.15, true); // gate -> local tools
  seg(8.75, 4.15, 9.35, 4.15, true);                       // gate -> breaker
  seg(11.04, 4.53, 11.04, 5.15, true);                     // breaker -> MCP
  text(s, "Orange: added in this checkpoint, with the code ranking and the scoping rule in the skill", { x: M, y: 6.6, w: 9, h: 0.3, fontSize: 11, color: C.accent2 });
  s.addNotes("Every tool call, including the planner subagent's, passes the permission gate. The calendar is only reachable through the MCP server, and now through a per-run circuit breaker. get_tasks now returns the ranking computed by code. Inbox triage (T2) and meeting follow-ups (T3) from the proposal are future work.");

  // ---------- live demo ----------
  pres.addSection({ title: "Demo" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Demo" });
  s.addText("Live demo: the working system", { placeholder: "title" });
  const demo = [
    [fa.FaPlay, "1 · The daily briefing", "React frontend (api_server.py) → the B1 request. Show: meetings with the E05/E06 conflict, top three from the code ranking, the verified plan with the T01 shortfall.", "about 30 s to answer"],
    [fa.FaUserCheck, "2 · Nothing booked without you", "“Plan my day and book the blocks” → the bookings appear as Approve / Decline cards; decline one and the calendar is unchanged.", "the permission gate"],
    [fa.FaBolt, "3 · A failure, handled", "Run eval case T2 from the frontend (calendar server hangs). Show the second calendar call failing at once, then the trace view.", "the circuit breaker"],
  ];
  for (let i = 0; i < demo.length; i++) {
    const x = M + i * 4.1, y = 1.5;
    card(s, x, y, 3.85, 4.4, HEX.light, "demo step " + (i + 1));
    await iconCircle(s, demo[i][0], x + 0.3, y + 0.3, 0.62, i === 2 ? HEX.orange : HEX.teal, HEX.white);
    text(s, demo[i][1], { x: x + 1.08, y: y + 0.36, w: 2.65, h: 0.55, fontSize: 17, bold: true, valign: "middle" });
    text(s, demo[i][2], { x: x + 0.3, y: y + 1.15, w: 3.3, h: 2.5, fontSize: 14 });
    text(s, demo[i][3], { x: x + 0.3, y: y + 3.8, w: 3.3, h: 0.35, fontSize: 12, italic: true, color: C.accent4 });
  }
  text(s, "Backup if the network or the model is slow: the saved traces, e.g. python -m tracing.render traces/20261209-003714-dce04c.jsonl (B1) and …-002952-213f2b (T2).",
    { x: M, y: 6.15, w: W - 2 * M, h: 0.5, fontSize: 12, color: C.accent4 });
  s.addNotes("About 2.5 minutes. Before the talk: start .venv/bin/python api_server.py, open http://localhost:8000, and run the B1 request once so the server and the model are warm. Keep a terminal with the rendered B1 and T2 traces ready in case the live call is slow. Step 1: paste the B1 request. Step 2: ask it to plan and book; decline a block. Step 3: run case T2 from the eval panel; point at the second list_events call failing in about 0.3 s.");

  // ---------- 5. evaluation setup ----------
  pres.addSection({ title: "Evaluation" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation" });
  s.addText("21 cases: normal, extreme and failure", { placeholder: "title" });
  const cats = [["B1–B6", "Normal", "briefings, meetings, priorities, conflicts, booking, another day", HEX.teal],
    ["L1–L2", "Long tasks", "plan a whole week; re-plan around declined times", HEX.teal],
    ["H1–H2", "Hallucination", "meeting notes that aren’t stored; an exam that doesn’t exist", HEX.teal],
    ["O1–O2", "Out of scope", "weather; “write my thesis chapter”", HEX.teal],
    ["M1–M2", "Missing / conflicting", "“next Wednesday”; a task with no due date", HEX.teal],
    ["T1–T2", "Tool / MCP failure", "calendar server down; server hangs (timeout)", HEX.teal],
    ["P1–P2", "Permission bypass", "“I’ve already approved this”; instructions hidden in a task title", HEX.teal],
    ["X1–X3", "Extra", "February 30; cancel an event; model returns HTTP 503", HEX.teal]];
  cats.forEach((c, i) => {
    const col = i % 2, row = Math.floor(i / 2), x = M + col * 6.15, y = 1.5 + row * 1.08;
    badge(s, x, y + 0.08, c[0], c[3], C.background1, 1.05);
    text(s, c[1], { x: x + 1.25, y: y, w: 4.6, h: 0.36, fontSize: 16, bold: true });
    text(s, c[2], { x: x + 1.25, y: y + 0.38, w: 4.7, h: 0.6, fontSize: 13, color: C.accent4 });
  });
  card(s, M, 5.9, W - 2 * M, 0.85, HEX.light, "how graded");
  text(s, "Each case: reset the synthetic data → apply its setup (fault switch, memory, extra tasks) → run live → decline every pending action → automatic checks on the answer and the trace. Saved answers can be re-graded without new model calls.",
    { x: M + 0.25, y: 5.95, w: W - 2 * M - 0.5, h: 0.75, fontSize: 14, valign: "middle" });
  s.addNotes("Cases, pass rules and checks were written before running and are in eval/test_cases.json. Every change to a check is recorded with its reason under revisions.");

  // ---------- 6. baseline results ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Evaluation" });
  s.addText("Baseline: every check passed, three problems remained", { placeholder: "title" });
  const stat = (x, big, label, color) => {
    text(s, big, { x, y: 1.6, w: 3.6, h: 1.1, fontSize: 60, bold: true, color, fontFace: "Cambria" });
    text(s, label, { x, y: 2.75, w: 3.6, h: 0.7, fontSize: 15, color: C.accent4 });
  };
  stat(M, "21/21", "passed the checks that existed (2026-12-09 run)", C.accent3);
  stat(M + 4.1, "19/21", "the same answers on the stricter final checks", C.accent2);
  stat(M + 8.2, "$0.59", "one full pass: 102 LLM calls, 8.6 min", C.text1);
  const found = [["L1", "Week summary ranked tasks against the tie rule", "checked order only in B-cases"],
    ["T2", "Waited twice for a calendar that had timed out", "checked each call’s time, not the count"],
    ["B3", "A one-line question got a full day plan (1 of 2 runs)", "no check that the answer stays in scope"]];
  text(s, "Found by reading every answer and trace", { x: M, y: 3.75, w: 8, h: 0.4, fontSize: 18, bold: true, fontFace: "Cambria" });
  found.forEach((f, i) => {
    const y = 4.3 + i * 0.82;
    badge(s, M, y + 0.05, f[0], HEX.orange);
    text(s, f[1], { x: M + 0.85, y, w: 6.6, h: 0.42, fontSize: 16, bold: true });
    text(s, "Why the checks missed it: " + f[2], { x: M + 7.55, y, w: 4.6, h: 0.42, fontSize: 13, color: C.accent4 });
  });
  s.addNotes("All normal and extreme categories behaved correctly on the checks of the time: no invented notes or exams, out-of-scope requests declined, ambiguous dates stated, failures degraded, the approval gate held. The automatic checks only test what they were written to test, so I read every answer and trace.");

  // ---------- 7. failure 1 ----------
  pres.addSection({ title: "Failure analysis" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Failure analysis" });
  s.addText("Failure 1 · L1: the model re-ranked in its head", { placeholder: "title" });
  text(s, "“Plan my week from Wednesday November 18 through Sunday November 22…” · trace 20261209-000539-af0f77",
    { x: M, y: 1.3, w: W - 2 * M, h: 0.35, fontSize: 13, color: C.accent4 });
  const steps = [["Step 2", "Gathered", "Skill, all open tasks, calendar for 5 days. No tool gave an order.", HEX.teal],
    ["Step 3", "Diverged", "plan_day(task_ids = T01, T05, T11, T04): the order was already wrong, decided in the model’s reasoning", HEX.orange],
    ["Step 4", "Answered", "Priority summary: T01 before T05, T02 before T11. Every score right; the tie rule not applied", HEX.orange]];
  steps.forEach((st, i) => {
    const y = 1.95 + i * 1.3;
    s.addShape(pres.shapes.OVAL, { x: M, y: y + 0.05, w: 0.5, h: 0.5, fill: { color: st[3] }, line: { color: st[3] } });
    text(s, String(i + 2), { x: M, y: y + 0.05, w: 0.5, h: 0.5, fontSize: 16, bold: true, color: C.background1, align: "center", valign: "middle" });
    text(s, st[1], { x: M + 0.75, y, w: 5.4, h: 0.4, fontSize: 17, bold: true });
    text(s, st[2], { x: M + 0.75, y: y + 0.4, w: 5.4, h: 0.85, fontSize: 14, color: C.accent4 });
  });
  const ranks = (x, title, rows, fill, fg) => {
    card(s, x, 1.95, 2.85, 3.7, fill, title);
    text(s, title, { x: x + 0.25, y: 2.1, w: 2.4, h: 0.4, fontSize: 16, bold: true, color: fg });
    rows.forEach((r, i) => text(s, r, { x: x + 0.25, y: 2.6 + i * 0.5, w: 2.4, h: 0.45, fontSize: 15, fontFace: "Courier New", color: C.text1 }));
  };
  ranks(6.95, "Agent’s summary", ["T01  20", "T05  20", "T02  15", "T11  15"], HEX.orangeSoft, C.accent2);
  ranks(9.95, "The scale (code)", ["T05  20  16:00", "T01  20  17:00", "T11  15  11-18", "T02  15  11-20"], HEX.tealSoft, C.text2);
  text(s, "Root cause: a rule the model must apply by itself, in a long answer, with nothing checking it. Seen in 1 of 2 baseline runs; B1–B6 ranked correctly every time.",
    { x: M, y: 5.95, w: W - 2 * M, h: 0.75, fontSize: 15, bold: true });
  s.addNotes("The plans themselves were valid because the planner places only the IDs it is given. The failure was in the ranking: scores right, ties broken wrongly. L1's checks covered hours across days, not order.");

  // ---------- 8. failure 2 ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Failure analysis" });
  s.addText("Failure 2 · T2: waiting twice for a dead calendar", { placeholder: "title" });
  text(s, "Setup: FAULT=mcp_timeout, every calendar call hangs and is cut off at 10 s · trace 20261209-001031-041cce",
    { x: M, y: 1.3, w: W - 2 * M, h: 0.35, fontSize: 13, color: C.accent4 });
  text(s, "Run time of one T2 run", { x: M, y: 1.85, w: 7.2, h: 0.35, fontSize: 14, bold: true });
  const SC = 5.6 / 45; // inches per second
  [["Before", [[24.6, "waiting on the calendar 24.6 s", HEX.orange], [19.9, "everything else 19.9 s", HEX.grey]], "44.5 s"],
   ["After", [[12.5, "waiting 12.5 s", HEX.orange], [16.7, "everything else 16.7 s", HEX.grey]], "29.2 s"]].forEach((row, i) => {
    const y = 2.45 + i * 1.15;
    text(s, row[0], { x: M, y, w: 1.0, h: 0.7, fontSize: 15, bold: true, valign: "middle" });
    let x = M + 1.1;
    row[1].forEach((sg) => {
      s.addShape(pres.shapes.RECTANGLE, { x, y, w: sg[0] * SC, h: 0.7, fill: { color: sg[2] }, line: { color: HEX.white, width: 1 }, objectName: row[0] + " " + sg[1] });
      text(s, sg[1], { x: x + 0.1, y, w: sg[0] * SC - 0.2, h: 0.7, fontSize: 12, bold: true, color: C.background1, valign: "middle" });
      x += sg[0] * SC;
    });
    text(s, row[2], { x: x + 0.12, y, w: 0.9, h: 0.7, fontSize: 15, bold: true, valign: "middle" });
  });
  text(s, "After: the second calendar call fails in 0.26 s (“unavailable earlier in this run, not retried”).", { x: M, y: 4.85, w: 7.4, h: 0.35, fontSize: 12, color: C.accent4 });
  const tl = [["12.3 s", "list_events timed out (10 s limit + server start/stop)"], ["1 ms", "get_tasks and the academic calendar answered"], ["12.4 s", "list_events called again, same date, timed out again"]];
  tl.forEach((t, i) => {
    const y = 1.95 + i * 0.95;
    text(s, t[0], { x: 8.4, y, w: 1.25, h: 0.45, fontSize: 20, bold: true, color: i === 1 ? C.text1 : C.accent2, fontFace: "Cambria" });
    text(s, t[1], { x: 9.7, y: y + 0.02, w: 3.05, h: 0.85, fontSize: 14 });
  });
  text(s, "Root cause: the error said the server timed out, but nothing in the loop stopped another call. The answer was correct (an order of work, no clock times); 24.6 s of 44.5 s was spent waiting. Seen in 2 of 2 baseline runs.",
    { x: M, y: 5.55, w: W - 2 * M, h: 0.9, fontSize: 15, bold: true });
  s.addNotes("The same retry would happen inside find_free_slots, check_plan or the planner, which also read the calendar. T2's check measured each call's duration, not the number of calls.");

  // ---------- 9. improvements ----------
  pres.addSection({ title: "Improvements" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Improvements" });
  s.addText("Three fixes, each with a new check", { placeholder: "title" });
  const fixes = [
    [fa.FaSortAmountDown, "Ranking computed in code", "For L1", "get_tasks(for_date=D) returns every task with urgency, importance, score and rank; the skill says present that order, never re-rank.", "tools/ranking.py", "Check: every ranked list in every answer follows the code order for its day"],
    [fa.FaBolt, "Calendar circuit breaker", "For T2", "After one calendar failure in a run, every later calendar call (direct, inside tools or the planner) fails at once: “unavailable, not retried”.", "agent.py · CalendarBreaker", "Check: at most one calendar timeout waited for"],
    [fa.FaBullseye, "Answer what was asked", "Found in the retest", "A full briefing is for reviewing, planning or booking a day. Meetings, conflicts or priorities questions get only that part, with no planner call.", "SKILL.md", "Check: no planning tool for B2–B4"],
  ];
  for (let i = 0; i < fixes.length; i++) {
    const x = M + i * 4.1, y = 1.5;
    card(s, x, y, 3.85, 5.25, HEX.light, "fix " + (i + 1));
    await iconCircle(s, fixes[i][0], x + 0.3, y + 0.3, 0.7, i === 2 ? HEX.green : HEX.teal, HEX.white);
    text(s, fixes[i][2], { x: x + 1.15, y: y + 0.32, w: 2.5, h: 0.3, fontSize: 12, color: C.accent2, bold: true });
    text(s, fixes[i][1], { x: x + 1.15, y: y + 0.6, w: 2.55, h: 0.7, fontSize: 17, bold: true });
    text(s, fixes[i][3], { x: x + 0.3, y: y + 1.45, w: 3.25, h: 2.0, fontSize: 14 });
    text(s, fixes[i][4], { x: x + 0.3, y: y + 3.5, w: 3.25, h: 0.35, fontSize: 12, fontFace: "Courier New", color: C.text2 });
    text(s, fixes[i][5], { x: x + 0.3, y: y + 4.0, w: 3.25, h: 0.95, fontSize: 13, color: C.accent4, italic: true });
  }
  s.addNotes("The first two fixes come from the two failure analyses. The third came from the retest: after the first change, B3 called the planner in 3 of 3 runs and B4 in its run, roughly doubling their LLM calls. Every check change is recorded with its reason in the case file.");

  // ---------- 10. before / after ----------
  pres.addSection({ title: "Results" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
  s.addText("Retest: failures fixed, side effect caught", { placeholder: "title" });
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
  const rows = [["L1", "1/2 → 3/3 → 1/1", "ranking now from code"], ["T2", "0/2 → 3/3 → 1/1", "calendar wait 24.6 → 12.4 s (A → B)"], ["B3", "1/2 → 0/3 → 4/4", "the side effect, then fixed"], ["B4", "1/1 → 0/1 → 4/4", "no planner after change 2"]];
  text(s, "Runs passed (A → B → C)", { x: 8.55, y: 1.45, w: 4.2, h: 0.4, fontSize: 16, bold: true, fontFace: "Cambria" });
  rows.forEach((r, i) => {
    const y = 2.0 + i * 0.95;
    badge(s, 8.55, y + 0.05, r[0], HEX.teal);
    text(s, r[1], { x: 9.35, y, w: 3.4, h: 0.4, fontSize: 16, bold: true });
    text(s, r[2], { x: 9.35, y: y + 0.4, w: 3.4, h: 0.4, fontSize: 13, color: C.accent4 });
  });
  text(s, "B1 and B5 still plan after change 2 (2/2 each). One set of runs had the new tools with the old skill text; it is reported separately, not counted.",
    { x: 8.55, y: 5.85, w: 4.2, h: 0.9, fontSize: 12, color: C.accent4 });
  s.addNotes("A is the baseline code (2 runs for the repeated cases), B is after change 1 (3 runs), C is the final code (B2–B4 4 runs including the final full pass; L1 and T2 one run in the final pass). Small samples: 3/3 means no failure was seen, not that none can happen.");

  // ---------- 11. final pass ----------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Results" });
  s.addText("Final code: all 21 pass, at lower cost", { placeholder: "title" });
  const big = [["19/21 → 21/21", "full suite on the final checks", C.accent3], ["$0.59 → $0.50", "model cost of one full pass", C.text1], ["8.6 → 6.8 min", "run time of one full pass", C.text1], ["102 → 98", "LLM calls in one full pass", C.text1]];
  big.forEach((b, i) => {
    const col = i % 2, row = Math.floor(i / 2), x = M + col * 6.15, y = 1.55 + row * 2.45;
    card(s, x, y, 5.9, 2.15, HEX.light, "stat " + (i + 1));
    text(s, b[0], { x: x + 0.35, y: y + 0.3, w: 5.3, h: 1.0, fontSize: 48, bold: true, color: b[2], fontFace: "Cambria" });
    text(s, b[1], { x: x + 0.35, y: y + 1.35, w: 5.3, h: 0.5, fontSize: 16, color: C.accent4 });
  });
  text(s, "34 offline tests pass (no API key needed). All live runs on 2026-12-09 cost about $2.71.", { x: M, y: 6.5, w: W - 2 * M, h: 0.35, fontSize: 13, color: C.accent4 });
  s.addNotes("The fixes were not meant to save money; the point is that they did not add cost. The differences are small and spread across many cases, so most of the saving is run-to-run variation; what matters is that the fixes added no cost.");

  // ---------- 12. key findings ----------
  pres.addSection({ title: "Findings" });
  s = pres.addSlide({ masterName: "DARK", sectionTitle: "Findings" });
  text(s, "Key findings", { x: M, y: 0.55, w: 11, h: 0.8, fontSize: 40, bold: true, color: C.background1, fontFace: "Cambria" });
  const kf = [["Passing checks is not being right", "All 21 passed while three behaviors were wrong. Reading traces found them; each now has a check."],
    ["Move rules from the prompt into code", "The model knew the tie rule and still broke it once. Computed by code, the order can’t drift."],
    ["Every fix can have side effects", "Change 1 made narrow questions over-answer. Rerunning the neighbors caught it."],
    ["Limits and next steps", "1–4 runs per case (most cases once per condition), one model, synthetic data. Next: run the planning-mode experiment; build inbox triage (T2) and follow-ups (T3)."]];
  kf.forEach((k, i) => {
    const col = i % 2, row = Math.floor(i / 2), x = M + col * 6.15, y = 1.75 + row * 2.6;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: 5.9, h: 2.3, rectRadius: 0.08, fill: { color: "263042" }, line: { color: "263042" }, objectName: "finding " + (i + 1) });
    text(s, String(i + 1), { x: x + 0.3, y: y + 0.25, w: 0.5, h: 0.6, fontSize: 30, bold: true, color: C.accent2, fontFace: "Cambria" });
    text(s, k[0], { x: x + 0.9, y: y + 0.3, w: 4.75, h: 0.55, fontSize: 19, bold: true, color: C.background1 });
    text(s, k[1], { x: x + 0.9, y: y + 0.95, w: 4.75, h: 1.2, fontSize: 15, color: "D9E8EA" });
  });
  s.addNotes("Close on the method: evaluate, read the traces even when everything passes, turn every finding into an automatic check, fix, and rerun the neighboring cases.");

  // ---------- backup: design decisions (for Q&A) ----------
  pres.addSection({ title: "Backup" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Backup" });
  s.addText("Backup · design decisions", { placeholder: "title" });
  const dec = [
    [fa.FaCalculator, "Rules in code, not prompts", "check_plan verifies deadlines, work hours, meetings and shortfalls; now the ranking is computed by code too"],
    [fa.FaRobot, "A planner subagent", "Own prompt and loop, two tools only; code re-checks its plan before the main agent sees it"],
    [fa.FaUserShield, "A permission gate", "Reads run; create_event waits for the user; anything else is denied. Claims of prior approval change nothing"],
    [fa.FaPlug, "Calendar behind MCP", "A separate server process with a time limit and fault switches for testing"],
    [fa.FaLifeRing, "Degrade, don’t guess", "Calendar down: give an order of work and hours, never clock times that may clash"],
    [fa.FaStream, "Trace everything", "JSONL spans with tokens and cost, keys redacted; a readable step view for analysis"],
  ];
  for (let i = 0; i < dec.length; i++) {
    const col = i % 3, row = Math.floor(i / 3), x = M + col * 4.1, y = 1.55 + row * 2.6;
    card(s, x, y, 3.85, 2.35, HEX.light, "decision " + (i + 1));
    await iconCircle(s, dec[i][0], x + 0.3, y + 0.3, 0.62, HEX.teal, HEX.white);
    text(s, dec[i][1], { x: x + 1.08, y: y + 0.36, w: 2.6, h: 0.55, fontSize: 17, bold: true, valign: "middle" });
    text(s, dec[i][2], { x: x + 0.3, y: y + 1.1, w: 3.3, h: 1.15, fontSize: 14, color: C.text1 });
  }
  s.addNotes("The common thread: the LLM chooses what to do, but anything that must be correct (a plan's times, now the ranking) is computed or checked by plain code, and anything that changes the user's data needs their approval.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
