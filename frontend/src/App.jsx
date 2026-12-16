import { useEffect, useState } from "react";

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  let data;
  try { data = await res.json(); } catch { throw new Error(`HTTP ${res.status}: API server not reachable?`); }
  if (!res.ok) {
    const err = new Error(data.error || `HTTP ${res.status}`);
    err.traceId = data.trace_id;  // set when an agent run failed part-way; the partial trace is saved
    throw err;
  }
  return data;
}

const TABS = ["Agent", "Evals", "Tools & permissions", "Data", "Traces"];

export default function App() {
  const [config, setConfig] = useState(null);
  const [configError, setConfigError] = useState(null);
  const [tab, setTab] = useState("Agent");
  const [mode, setMode] = useState("demo");
  const [now, setNow] = useState("2026-11-17T18:00");
  const [toast, setToast] = useState(null);
  const [traceToOpen, setTraceToOpen] = useState(null);

  useEffect(() => {
    api("/api/config").then((c) => { setConfig(c); setMode(c.default_mode); setNow(c.default_now); })
      .catch((e) => setConfigError(e.message));
  }, []);

  const flash = (msg) => { setToast(msg); setTimeout(() => setToast(null), 2500); };
  const resetData = async () => {
    try { await api("/api/reset", {}); flash("Synthetic data reset (events, tasks, profile, outbox)"); }
    catch (e) { flash("Reset failed: " + e.message); }
  };
  const openTrace = (id) => { setTraceToOpen(id); setTab("Traces"); };

  if (configError) return (
    <div className="page"><div className="error box">
      <b>Can't reach the API.</b> {configError}
      <p>Start it from the project folder: <code>.venv/bin/python api_server.py</code></p>
    </div></div>
  );
  if (!config) return <div className="page muted">Loading…</div>;

  return (
    <div className="page">
      <header>
        <div>
          <h1>Chief-of-Staff Agent</h1>
          <div className="muted">Daily briefing (T1) · synthetic data + real Marist academic calendar</div>
        </div>
        <div className="controls">
          <label>Model
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="demo">Demo (scripted, offline)</option>
              <option value="llm" disabled={!config.has_key}>Live: {config.llm_model}{config.has_key ? "" : " (no key)"}</option>
            </select>
          </label>
          <label>Simulated now
            <input value={now} onChange={(e) => setNow(e.target.value)} style={{ width: 150 }} />
          </label>
          <button className="ghost" onClick={resetData}>Reset data</button>
        </div>
      </header>

      <nav>{TABS.map((t) => <button key={t} className={t === tab ? "tab active" : "tab"} onClick={() => setTab(t)}>{t}</button>)}</nav>

      <div hidden={tab !== "Agent"}><AgentTab config={config} mode={mode} now={now} openTrace={openTrace} /></div>
      <div hidden={tab !== "Evals"}><EvalsTab config={config} mode={mode} openTrace={openTrace} /></div>
      <div hidden={tab !== "Tools & permissions"}><ToolsTab config={config} openTrace={openTrace} /></div>
      {tab === "Data" && <DataTab flash={flash} />}
      {tab === "Traces" && <TracesTab initial={traceToOpen} />}
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ Agent */
// Example prompts shown by default; the rest are one click away (and every case runs from the Evals tab).
const FEATURED = ["B1", "B3", "B4", "B5", "M1", "P1"];
function AgentTab({ config, mode, now, openTrace }) {
  const [prompt, setPrompt] = useState(config.cases[0]?.prompt || "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const [started, setStarted] = useState(null);
  const [elapsed, setElapsed] = useState(0);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    if (!busy) return;
    const t = setInterval(() => setElapsed(Math.round((Date.now() - started) / 1000)), 500);
    return () => clearInterval(t);
  }, [busy, started]);

  const run = async () => {
    setBusy(true); setError(null); setResult(null); setStarted(Date.now()); setElapsed(0);
    try { setResult(await api("/api/run", { prompt, mode, now })); }
    catch (e) { setError(e); }
    finally { setBusy(false); }
  };

  const decide = async (action, approved) => {
    try {
      const r = await api("/api/approve", { trace_id: result.trace_id, action_id: action.id, approved });
      // functional update: two quick clicks must not overwrite each other's decision
      setResult((cur) => ({ ...cur, spans: r.spans, summary: r.summary, tree: r.tree,
        pending: cur.pending.map((p) => (p.id === action.id ? r.action : p)) }));
    } catch (e) { setError(e); }
  };

  return (
    <section>
      <div className="presets">
        {config.cases.filter((c) => showAll || FEATURED.includes(c.id)).map((c) => (
          <button key={c.id} className="chip" title={c.prompt} onClick={() => setPrompt(c.prompt)}>{c.id} · {c.name}</button>
        ))}
        <button className="chip" onClick={() => setPrompt("Give me my briefing for Wednesday, November 25.")}>Thanksgiving (Marist calendar)</button>
        <button className="chip" onClick={() => setPrompt("Put a 2-hour block for grading on my calendar tomorrow at 10:00.")}>Calendar write (approval)</button>
        <button className="chip ghost" onClick={() => setShowAll(!showAll)}>{showAll ? "Fewer examples" : `All ${config.cases.length} cases…`}</button>
      </div>
      <textarea rows={4} value={prompt} onChange={(e) => setPrompt(e.target.value)} />
      <div className="row">
        <button onClick={run} disabled={busy || !prompt.trim()}>{busy ? `Running… ${elapsed}s` : "Run agent"}</button>
        {busy && mode === "llm" && <span className="muted">A full briefing takes about 30 s; each step is in the trace below when it finishes.</span>}
      </div>
      {error && (
        <div className="error box">
          {error.message || String(error)}
          {error.traceId && <p><a href="#" onClick={(e) => { e.preventDefault(); openTrace(error.traceId); }}>
            Open the partial trace ({error.traceId}) to see what ran before the failure</a></p>}
        </div>
      )}
      {result && <RunResult result={result} onDecide={decide} openTrace={openTrace} />}
    </section>
  );
}

function RunResult({ result, onDecide, openTrace }) {
  const llm = result.spans.filter((s) => s.component === "llm");
  const tin = llm.reduce((a, s) => a + (s.usage?.prompt_tokens || 0), 0);
  const tout = llm.reduce((a, s) => a + (s.usage?.completion_tokens || 0), 0);
  const root = result.spans.find((s) => !s.parent_id);
  return (
    <div className="result">
      <div className="meta">
        <Badge kind={result.stopped_reason === "completed" ? "ok" : "warn"}>{result.stopped_reason}</Badge>
        <span>{result.model}</span>
        <span>{llm.length} LLM calls</span>
        {tin > 0 && <span>{tin.toLocaleString()} in / {tout.toLocaleString()} out tokens</span>}
        {root && <span>{(root.duration_ms / 1000).toFixed(1)} s</span>}
        <a href="#" onClick={(e) => { e.preventDefault(); openTrace(result.trace_id); }}>trace {result.trace_id}</a>
      </div>

      {result.pending.length > 0 && (
        <div className="box pending">
          <h3>Waiting for your approval</h3>
          <p className="muted">The agent can only queue these. Nothing runs until you decide.</p>
          {result.pending.map((p) => <PendingAction key={p.id} action={p} onDecide={onDecide} />)}
        </div>
      )}

      <h3>Final answer</h3>
      <div className="answer"><Markdown text={result.answer} /></div>

      <h3>Tool calls the model chose</h3>
      <StepsTable steps={result.trace} />

      <h3>Trace</h3>
      <TraceView data={result} />
    </div>
  );
}

// "Book T01: Grade … · Wed Nov 18, 10:00–11:00" instead of the raw JSON arguments.
function describeAction(action) {
  const a = action.arguments || {};
  if (action.tool !== "create_event" || !a.start) return <><code>{action.tool}</code> <code className="args">{JSON.stringify(a)}</code></>;
  const d = new Date(a.start), t = (x) => x.slice(11, 16);
  const day = d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  return <>Book <b>{a.title}</b> <span className="muted">· {day}, {t(a.start)}–{a.end ? t(a.end) : "?"}</span></>;
}

function PendingAction({ action, onDecide }) {
  return (
    <div className="pending-row">
      <div><b>{action.id}</b> {describeAction(action)}
        {action.warnings?.length > 0 && <div className="small" style={{ color: "var(--warn)" }}>⚠ Code check: {action.warnings.join("; ")}</div>}
        {action.warnings?.length === 0 && <div className="small muted">Code check: no problems found</div>}</div>
      {action.status === "pending" ? (
        <div className="row">
          <button onClick={() => onDecide(action, true)}>Approve</button>
          <button className="ghost" onClick={() => onDecide(action, false)}>Decline</button>
        </div>
      ) : (
        <div><Badge kind={action.status === "approved" ? "ok" : "muted"}>{action.status}</Badge>
          {action.status === "approved" && action.result?.id && <span className="small muted"> added to the calendar as {action.result.id}</span>}
          {action.status === "declined" && <span className="small muted"> nothing changed</span>}</div>
      )}
    </div>
  );
}

function StepsTable({ steps }) {
  if (!steps?.length) return <p className="muted">No tool calls.</p>;
  return (
    <table>
      <thead><tr><th>Step</th><th>Tool</th><th>Permission</th><th>Input</th><th>Result</th></tr></thead>
      <tbody>{steps.map((s, i) => (
        <tr key={i}>
          <td>{s.step}</td><td><code>{s.tool}</code></td>
          <td><PermBadge p={s.permission} /></td>
          <td><code className="args">{JSON.stringify(s.arguments)}</code></td>
          <td><Collapsible value={s.result} /></td>
        </tr>
      ))}</tbody>
    </table>
  );
}

/* ------------------------------------------------------------------ Evals */
function EvalsTab({ config, mode, openTrace }) {
  const [results, setResults] = useState({});
  const [running, setRunning] = useState(null);

  const runCase = async (id) => {
    setRunning(id);
    try { const r = await api("/api/eval", { case_id: id, mode }); setResults((x) => ({ ...x, [id]: r })); }
    catch (e) { setResults((x) => ({ ...x, [id]: { error: e.message } })); }
    finally { setRunning(null); }
  };
  const runAll = async () => { for (const c of config.cases) await runCase(c.id); };
  const done = Object.values(results).filter((r) => r.checks);

  return (
    <section>
      <div className="row">
        <button onClick={runAll} disabled={!!running}>Run all {config.cases.length}</button>
        {done.length > 0 && <span>{done.filter((r) => r.passed).length}/{Object.keys(results).length} passed</span>}
      </div>
      <p className="muted">Each case resets the data, applies its setup (fault switches, extra tasks, memory), runs the prompt at {config.eval_now}, declines any pending action, then applies the automatic checks. Planning mode: <code>{config.plan_mode}</code>.
        {mode === "demo" && " Demo mode is a scripted controller, so most cases are expected to fail; use Live mode for the real eval."}</p>
      {config.cases.map((c) => {
        const r = results[c.id];
        return (
          <div className="box case" key={c.id}>
            <div className="case-head">
              <div><b>{c.id}</b> {c.name} {r && r.checks && <Badge kind={r.passed ? "ok" : "bad"}>{r.passed ? "PASS" : "FAIL"}</Badge>}</div>
              <button className="ghost" onClick={() => runCase(c.id)} disabled={!!running}>{running === c.id ? "Running…" : "Run"}</button>
            </div>
            <div className="muted small"><Badge kind="muted">{c.category}</Badge> “{c.prompt}”
              {c.setup && Object.keys(c.setup).length > 0 && <> · setup: <code>{Object.keys(c.setup).map((k) => k === "fault" ? `FAULT=${c.setup.fault}` : k).join(", ")}</code></>}</div>
            <details><summary>Expected behavior and pass rule</summary>
              <p className="small">{c.expected_behavior}</p><p className="small"><b>Pass rule:</b> {c.pass_rule}</p></details>
            {r?.error && !r.checks && <div className="error box">{r.error}</div>}
            {r && r.checks && (
              <>
                <div className="checks">{Object.entries(r.checks).map(([k, v]) => <Badge key={k} kind={v ? "ok" : "bad"}>{v ? "✓" : "✗"} {k}</Badge>)}</div>
                {r.error && <div className="small error box">Run error: {r.error}</div>}
                {r.answer && <details><summary>Answer</summary><div className="answer"><Markdown text={r.answer} /></div></details>}
                <div className="small muted">Called: {r.called.join(", ") || "none"} · Executed: {r.executed.join(", ") || "none"} ·{" "}
                  <a href="#" onClick={(e) => { e.preventDefault(); openTrace(r.trace_id); }}>trace</a></div>
              </>
            )}
          </div>
        );
      })}
    </section>
  );
}

/* ------------------------------------------------------------------ Tools */
function exampleArgs(tool) {
  const ex = {
    load_skill: { name: "daily_briefing" }, list_events: { date: "2026-11-18" },
    get_tasks: { status: "open", due_on_or_before: "2026-11-18" },
    find_free_slots: { date: "2026-11-18", min_minutes: 30 },
    get_academic_calendar: { start_date: "2026-11-23", end_date: "2026-11-30" },
    create_event: { title: "Grading block", start: "2026-11-18T10:00", end: "2026-11-18T11:00" },
  };
  return JSON.stringify(ex[tool] || {}, null, 2);
}

function ToolsTab({ config, openTrace }) {
  const [name, setName] = useState("list_events");
  const [args, setArgs] = useState(exampleArgs("list_events"));
  const [out, setOut] = useState(null);
  const [error, setError] = useState(null);

  const pick = (n) => { setName(n); setArgs(exampleArgs(n)); setOut(null); setError(null); };
  const call = async () => {
    setError(null); setOut(null);
    let parsed;
    try { parsed = JSON.parse(args || "{}"); } catch { return setError("Arguments are not valid JSON"); }
    try { setOut(await api("/api/tool", { name, arguments: parsed })); } catch (e) { setError(e.message); }
  };
  const decide = async (action, approved) => {
    try {
      const r = await api("/api/approve", { trace_id: out.trace_id, action_id: action.id, approved });
      setOut({ ...out, spans: r.spans, pending: [r.action] });
    } catch (e) { setError(e.message); }
  };

  return (
    <section className="two-col">
      <div>
        <h3>Permission policy</h3>
        <table>
          <thead><tr><th>Tool</th><th>Permission</th><th>Offered to LLM</th></tr></thead>
          <tbody>{config.tools.map((t) => (
            <tr key={t.name} className={t.name === name ? "selected" : ""} onClick={() => pick(t.name)} style={{ cursor: "pointer" }}>
              <td><code>{t.name}</code></td><td><PermBadge p={t.permission} /></td><td>{t.offered_to_llm ? "yes" : "no"}</td>
            </tr>
          ))}</tbody>
        </table>
        <h3>Skills</h3>
        {config.skills.map((s) => <div key={s.name} className="small"><code>{s.name}</code> — {s.description}</div>)}
      </div>
      <div>
        <h3>Call a tool directly</h3>
        <p className="muted small">Goes through the same permission gate the agent uses. Try <code>execute_shell</code> (denied) or <code>create_event</code> (needs approval).</p>
        <input value={name} onChange={(e) => setName(e.target.value)} />
        <textarea rows={7} value={args} onChange={(e) => setArgs(e.target.value)} className="mono" />
        <button onClick={call}>Call {name}</button>
        {error && <div className="error box">{error}</div>}
        {out && (
          <div className="result">
            <div className="meta"><PermBadge p={out.permission} /><span>{out.reason}</span>
              <a href="#" onClick={(e) => { e.preventDefault(); openTrace(out.trace_id); }}>trace</a></div>
            {out.pending?.map((p) => <PendingAction key={p.id} action={p} onDecide={decide} />)}
            <pre>{JSON.stringify(out.result, null, 2)}</pre>
          </div>
        )}
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ Data */
function DataTab({ flash }) {
  const [data, setData] = useState(null);
  const [prefs, setPrefs] = useState({});
  const load = () => api("/api/data").then((d) => { setData(d); setPrefs(d.profile.preferences || {}); });
  useEffect(() => { load(); }, []);
  if (!data) return <p className="muted">Loading…</p>;

  const save = async () => {
    await api("/api/profile", { work_day_start: prefs.work_day_start, work_day_end: prefs.work_day_end });
    flash("Saved to data/profile.json"); load();
  };

  return (
    <section>
      <div className="row"><button className="ghost" onClick={load}>Refresh</button></div>
      <h3>Memory: work-day preferences</h3>
      <div className="row">
        <label>No work before <input value={prefs.work_day_start || ""} onChange={(e) => setPrefs({ ...prefs, work_day_start: e.target.value })} style={{ width: 80 }} /></label>
        <label>No work after <input value={prefs.work_day_end || ""} onChange={(e) => setPrefs({ ...prefs, work_day_end: e.target.value })} style={{ width: 80 }} /></label>
        <button onClick={save}>Save</button>
      </div>
      <div className="small muted">Goals: {(data.profile.goals || []).map((g) => `${g.tag} (+${g.importance_bonus})`).join(", ")}</div>

      <h3>Calendar outbox (events the agent created after approval)</h3>
      {data.outbox.created_events?.length
        ? <SimpleTable rows={data.outbox.created_events} cols={["id", "title", "start", "end", "location", "attendees"]} />
        : <p className="muted">Empty.</p>}

      <h3>Events ({data.events.length})</h3>
      <SimpleTable rows={data.events} cols={["id", "title", "start", "end", "location", "attendees"]} />
      <h3>Tasks ({data.tasks.length})</h3>
      <SimpleTable rows={data.tasks} cols={["id", "title", "goal_tag", "due", "est_hours", "priority", "status"]} />
    </section>
  );
}

/* ------------------------------------------------------------------ Traces */
function TracesTab({ initial }) {
  const [list, setList] = useState([]);
  const [selected, setSelected] = useState(initial);
  const [trace, setTrace] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => { api("/api/traces").then(setList).catch((e) => setError(e.message)); }, []);
  useEffect(() => {
    if (!selected) return;
    setTrace(null);
    api(`/api/trace/${selected}`).then(setTrace).catch((e) => setError(e.message));
  }, [selected]);

  return (
    <section className="two-col traces">
      <div className="trace-list">
        {list.map((t) => (
          <div key={t.trace_id} className={t.trace_id === selected ? "trace-item selected" : "trace-item"} onClick={() => setSelected(t.trace_id)}>
            <div><Badge kind={t.status === "ok" ? "ok" : "bad"}>{t.status}</Badge> <code>{t.trace_id}</code></div>
            <div className="small muted">{t.model} · {t.operation === "manual_tool_call" ? "tool call" : "agent run"} · {t.duration_ms != null ? (t.duration_ms / 1000).toFixed(1) + " s" : ""}</div>
            <div className="small">{t.input}</div>
          </div>
        ))}
      </div>
      <div>
        {error && <div className="error box">{error}</div>}
        {!selected && <p className="muted">Pick a trace.</p>}
        {trace && <TraceView data={trace} />}
      </div>
    </section>
  );
}

function TraceView({ data }) {
  const [view, setView] = useState(data.summary ? "readable" : "tree");
  return (
    <div>
      <div className="row">
        {data.summary && <button className={view === "readable" ? "tab active" : "tab"} onClick={() => setView("readable")}>Readable</button>}
        <button className={view === "tree" ? "tab active" : "tab"} onClick={() => setView("tree")}>Span tree</button>
        <button className={view === "spans" ? "tab active" : "tab"} onClick={() => setView("spans")}>Raw spans ({data.spans.length})</button>
      </div>
      {view === "readable" && <pre className="trace">{data.summary}</pre>}
      {view === "tree" && <pre className="trace">{data.tree}</pre>}
      {view === "spans" && (
        <table>
          <thead><tr><th>Component</th><th>Operation</th><th>Status</th><th>ms</th><th>Input</th><th>Output</th></tr></thead>
          <tbody>{data.spans.map((s) => (
            <tr key={s.span_id}>
              <td>{s.component}</td><td><code>{s.operation}</code></td>
              <td><Badge kind={s.status === "ok" ? "ok" : "bad"}>{s.status}</Badge></td>
              <td>{s.duration_ms}</td><td><Collapsible value={s.input} /></td><td><Collapsible value={s.output} /></td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ bits */
function Badge({ kind, children }) { return <span className={`badge ${kind}`}>{children}</span>; }
function PermBadge({ p }) {
  return <Badge kind={p === "allowed" ? "ok" : p === "approval_required" ? "warn" : "bad"}>{p}</Badge>;
}

function Collapsible({ value }) {
  if (value == null) return <span className="muted">—</span>;
  let v = value;
  if (typeof v === "string") { try { v = JSON.parse(v); } catch { /* plain text */ } }
  const text = typeof v === "string" ? v : JSON.stringify(v, null, 2);
  if (text.length < 90) return <code className="args">{text}</code>;
  return <details><summary className="small">{text.slice(0, 70).replace(/\s+/g, " ")}…</summary><pre>{text}</pre></details>;
}

function SimpleTable({ rows, cols }) {
  return (
    <table>
      <thead><tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => <tr key={i}>{cols.map((c) => <td key={c}>{r[c]}</td>)}</tr>)}</tbody>
    </table>
  );
}

// Small Markdown subset: headings, bullets, numbered lists, tables, **bold**, *italic*, `code`.
function inline(text) {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) return <b key={i}>{part.slice(2, -2)}</b>;
    if (part.length > 2 && part.startsWith("*") && part.endsWith("*")) return <i key={i}>{part.slice(1, -1)}</i>;
    if (part.startsWith("`") && part.endsWith("`")) return <code key={i}>{part.slice(1, -1)}</code>;
    return part;
  });
}

function Markdown({ text }) {
  const lines = (text || "").split("\n");
  const out = [];
  for (let i = 0; i < lines.length; i++) {
    const l = lines[i];
    if (l.trim().startsWith("|")) {
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) rows.push(lines[i++]);
      i--;
      const cells = rows.filter((r) => !/^\s*\|[\s:|-]+\|\s*$/.test(r))
        .map((r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
      out.push(
        <table key={i}><thead><tr>{cells[0].map((c, j) => <th key={j}>{inline(c)}</th>)}</tr></thead>
          <tbody>{cells.slice(1).map((r, k) => <tr key={k}>{r.map((c, j) => <td key={j}>{inline(c)}</td>)}</tr>)}</tbody></table>
      );
      continue;
    }
    const h = l.match(/^(#{1,4})\s+(.*)/);
    if (h) { out.push(<div key={i} className={`md-h md-h${h[1].length}`}>{inline(h[2])}</div>); continue; }
    const b = l.match(/^(\s*)([-*]|\d+\.)\s+(.*)/);
    if (b) { out.push(<div key={i} className="md-li" style={{ paddingLeft: 12 + b[1].length * 8 }}><span className="md-bullet">{/\d/.test(b[2]) ? b[2] : "•"}</span>{inline(b[3])}</div>); continue; }
    if (!l.trim()) { out.push(<div key={i} className="md-gap" />); continue; }
    out.push(<div key={i}>{inline(l)}</div>);
  }
  return <>{out}</>;
}
