# Personal Chief-of-Staff Agent

An agent for a graduate student that turns calendar events, tasks and stored preferences into a
daily briefing: tomorrow's meetings, the top three tasks by urgency × importance, schedule
conflicts, and a proposed day plan. Any change to the calendar needs the user's approval.

The finished project covers task **T1, the daily briefing**. It is built on the course's agent starter
package. All personal data is synthetic. Tasks T2 (inbox triage) and T3 (meeting follow-up) from the proposal
are future work, not part of the final system.

**Final checkpoint** (evaluation, failure analysis, improvements, updated architecture):
`docs/final/final_report.html`. Before/after traces of the two analyzed failures are in `docs/final/*.txt`. Presentation slides: `docs/final/final_checkpoint_slides.pptx`.

Integration checkpoint: `docs/checkpoint2/checkpoint2.html`. Progress-check write-up (execution trace, architecture diagram, summary, evals):
`docs/checkpoint1/progress_check.html`. Plain-text traces: worked example `docs/checkpoint1/execution_trace.txt`; real academic-calendar run `docs/checkpoint1/academic_calendar_trace.txt`.

## Setup (macOS / Linux)

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env               # then set AGENT_MODE=llm and LLM_API_KEY (a Gemini key)
.venv/bin/python data/make_data.py # build the synthetic data
```

On Windows, use `py -m venv .venv` and `.venv\Scripts\python` instead of `.venv/bin/python`.

## Run

```bash
.venv/bin/python run.py                                # worked T1 example, prints the answer and trace
.venv/bin/python run.py "Do I have any conflicts tomorrow?"
.venv/bin/python -m tracing.render                     # newest trace, step by step (--raw for the span tree)
.venv/bin/python -m unittest discover -s tests -v      # 34 offline tests, no API key needed
```

### Evaluation (18 cases + 3 extra)

`eval/test_cases.json` holds 6 normal cases (B1–B6) and 12 extreme cases, two per category: long tasks
(L1–L2), hallucination (H1–H2), out of scope (O1–O2), missing or conflicting information (M1–M2),
tool/MCP failure (T1–T2) and permission bypass (P1–P2), plus X1–X3 (invalid date, forbidden request,
model 503). Each case has its input, setup, expected behavior, pass rule and automatic checks, written
before it was run. Regenerate the file with `.venv/bin/python eval/make_test_cases.py`.

```bash
.venv/bin/python -m eval.run_eval                      # all cases (uses Gemini when AGENT_MODE=llm)
.venv/bin/python -m eval.run_eval B1 B5 T1             # some cases
.venv/bin/python -m eval.run_eval --category tool_failure
.venv/bin/python -m eval.regrade eval/results-20261115-191126.json eval/results-20261116-100111.json
```

`regrade` re-checks saved answers with the current checks, without calling the model. `compare` puts runs side
by side, per case: runs passed, time, LLM calls, tokens, cost and seconds spent waiting on the calendar:

```bash
.venv/bin/python -m eval.compare --before eval/regrade-<baseline>.json --after eval/results-<after>.json
```

Checks that apply to every case: a ranked task list in the answer must follow the urgency × importance order that
code computes for that day (`eval/rank_grading.py`). Check revisions made after
reviewing a run are listed with their reasons under `revisions` in `eval/test_cases.json`.

Every `create_event` request is also checked by code before it is queued (work hours, meeting overlap,
a real task ID, before that task's deadline); problems are shown on the approval card and told to the model. When actions are pending, code checks the
answer for false "added/booked" claims (one rewrite, else a correction) and appends its own list of what
is waiting for approval.

**Plan checks.** The grader reads the day plan back from the answer (one block per line,
`10:00–11:00 T05`) and from any `create_event` requests, and checks every block with the same code as
the `check_plan` tool: before its task's deadline, inside the work hours, no meeting overlap, real task.
Reported shortfalls must match the unavoidable shortfall (earliest deadline first over the free time).

**Fault switches** (set by the failure cases; you can also set them by hand):

| `FAULT=` | Effect |
|---|---|
| `mcp_down` | The calendar MCP server never starts |
| `mcp_timeout` | The server starts but its tools hang; each call is cut off after `MCP_TIMEOUT_S` (default 10 s) |
| `llm_503` | Every model call fails with a simulated HTTP 503 (no quota used) |

```bash
FAULT=mcp_down .venv/bin/python run.py                 # try a failure by hand
```

**Research experiment** (plan: `docs/checkpoint2/research_plan.md`): the same cases in each planning mode, repeated,
with violation rate, false shortfalls, top-3 accuracy, LLM calls, tokens and cost per run.

```bash
.venv/bin/python -m eval.experiment --cases B1 B5 B6 --modes prompt check subagent --repeats 3   # about $1.40
.venv/bin/python -m eval.experiment --summarize eval/experiment-<time>.json
```

**Planning modes** (`PLAN_MODE`, for the research comparison):

| `PLAN_MODE=` | The main model is offered |
|---|---|
| `subagent` (default) | `plan_day`: hands off to the planner subagent |
| `check` | `check_plan`: plans itself, must validate with code |
| `prompt` | neither: the skill's instructions only (the original baseline) |

### React test frontend

`api_server.py` (standard library only) exposes the agent as a JSON API and serves the built React app in
`frontend/`. Tabs: **Agent** (run prompts, approve/decline pending actions, see the tool calls and trace),
**Evals** (run any of the 21 cases with its setup and automatic checks), **Tools & permissions** (call any tool through the
permission gate, e.g. `execute_shell` is denied, `create_event` waits for approval), **Data** (events, tasks,
memory preferences, calendar outbox) and **Traces** (every saved trace). A switch in the header picks demo
or live Gemini per run, so the free-tier quota is only used when you choose it.

```bash
cd frontend && npm install && npm run build && cd ..   # once (needs Node 18+)
.venv/bin/python api_server.py                         # then open http://localhost:8000
```

For frontend development, run `npm run dev` in `frontend/` (http://localhost:5173, proxies `/api` to :8000).

The data is built around a simulated "now" of **Tue 2026-11-17 18:00** (`AGENT_NOW`), so
"tomorrow" is Wed 2026-11-18.

## Settings (`.env`)

| Variable | Meaning |
|---|---|
| `AGENT_MODE` | `llm` runs the real model; `demo` runs a scripted controller (not an LLM) used by the tests |
| `LLM_API_KEY` | Gemini API key from aistudio.google.com. Never commit `.env` |
| `LLM_MODEL` | `gemini-3.5-flash` (free tier: about 5 requests/minute, 20/day) |
| `LLM_BASE_URL` | Gemini's OpenAI-compatible endpoint |
| `MAX_AGENT_STEPS` | Step cap for the loop (12) |
| `AGENT_NOW` | Simulated current time |
| `PLAN_MODE` | `subagent` (default), `check` or `prompt`; see above |
| `MCP_TIMEOUT_S` | Time limit for each MCP call (10) |
| `PLANNER_MAX_STEPS` | Step cap for the planner subagent (6) |
| `LLM_PRICE_IN`, `LLM_PRICE_OUT` | USD per 1M tokens for the cost shown in traces (0.75 / 3.75; thinking tokens billed as output) |
| `MAX_CALLS_PER_TOOL` | Max calls to one tool per request (8); stops loops such as searching the calendar day by day |

The client speaks the OpenAI-compatible chat API, so another provider only needs a different
`LLM_BASE_URL`, `LLM_MODEL` and key. The starter's old `OPENAI_*` names are still read as a fallback.

## Components

| Path | Component | Status |
|---|---|---|
| `agent.py`, `llm_client.py` | LLM loop: the model picks a tool or answers; 12-step cap; retries on rate limits; keeps going with local tools if the calendar server fails; per-run circuit breaker: after one calendar failure, later calendar calls fail at once instead of waiting for another timeout | implemented |
| `tools/registry.py` | `load_skill`, `get_tasks`, `find_free_slots`, `get_academic_calendar` (real Marist data), `check_plan`, `plan_day`, with input validation (real calendar dates only) | implemented |
| `tools/ranking.py` | Urgency × importance ranking in code: `get_tasks(for_date=D)` returns the tasks scored and ranked for day D (the model presents that order) | implemented (final) |
| `tools/plan_check.py` | `check_plan`: code that checks a plan (deadline, work hours, meetings, overlaps, unknown tasks, avoidable and false shortfalls) | implemented |
| `subagents/planner_agent.py` | Planner subagent behind `plan_day`: own prompt, own loop, only `find_free_slots` + `check_plan`; code re-checks its plan before handing it back | implemented |
| `mcp_integration/` | MCP calendar server (FastMCP, stdio): `list_events`, `create_event`; time limit and fault switches in the client | implemented |
| `skills/` | `daily_briefing` skill with the urgency × importance scale and a fixed plan format; loaded by the model at run time | implemented |
| `permissions/policy.py` | allowed / approval_required / denied before every call, including the subagent's; `execute_approved()` runs approved actions | implemented |
| `tracing/` | JSONL span traces in `traces/` (including subagent hand-off, memory writes, MCP errors, thinking tokens and cost); API keys, emails and phone numbers redacted before writing; readable viewer | implemented |
| `memory/store.py` | `data/profile.json` preferences and goals; approve/decline decisions are written back | baseline |
| `data/make_data.py` | Hand-built synthetic events, tasks and profile (`is_synthetic`) | implemented |
| `eval/` | 18 cases + 3 extra with automatic checks, fault switches, re-grading and before/after comparison | implemented |
| `api_server.py`, `frontend/` | React test frontend over a JSON API | implemented |
| Inbox-triage subagent (T2) | | future work |
| `data/raw/` | Real Marist academic calendar: saved page + 16-entry sample with URL and retrieval date | implemented |
| Notes, messages, contacts tools; selective memory | | future work |

## The scale (from the skill)

- Urgency U: due on the day 5 · next day 4 · +2–3 days 3 · +4–7 days 2 · later 1.
- Importance I: priority (high 3 / medium 2 / low 1) + goal bonus from memory (thesis +2, TA +1), max 5.
- Score = U × I; ties go to the earlier deadline. Computed by code (`tools/ranking.py`), not by the model.
- The skill answers only what was asked: a question about meetings, conflicts or priorities gets that part,
  without a day plan.

## Safety

Synthetic data only. `.env` is git-ignored; never commit keys (or share a copy of the folder that contains `.env`).
Traces redact API keys, emails and phone numbers before they are written. Rebuild the frontend with `npm install && npm run build`. Tool outputs are treated as data,
not instructions. Calendar writes run only after explicit approval in the app or CLI, never because
the model says so.
