# Independent investigation: do code checks make day plans correct?

## Research question

When an LLM agent builds a day plan, does checking the plan with deterministic code reduce
scheduling mistakes compared with giving the model the rules in its instructions only, and what
does that cost in model calls, tokens, money and time?

Sub-questions:

1. Is it enough to give the main model a checker it must call (`check_plan`), or does a dedicated
   planner subagent that must pass the checker do better?
2. Which mistakes remain in each condition (deadline, work hours, meeting overlap, made-up shortfalls)?

## Why this question

In the first evaluation (2026-11-15/16), the prompt-only agent passed its automatic checks while
its plans were wrong: B1, B3 and B5 put T01 grading blocks after T01's 17:00 deadline, and B1 and B5
reported a 0.25 h shortfall for T11 that does not exist. After plan quality became an automatic check,
all three failed. With the planner subagent (2026-11-30), B1 and B5 passed, and in B5 the subagent's
first plans failed `check_plan` twice before it handed back a valid one. That is one run per case,
with a changed skill as well, so it motivates the experiment but does not answer the question.

## Hypotheses

- **H1:** `check` and `subagent` have a lower rule-violation rate per plan block than `prompt`.
- **H2:** `check` and `subagent` make no false shortfall claims; `prompt` makes some.
- **H3:** `subagent` costs more (LLM calls, tokens, time) than `check`, which costs more than `prompt`.

## Conditions (the only thing that changes)

| `PLAN_MODE` | What the main model gets for planning |
|---|---|
| `prompt` | Nothing extra: the skill's rules ("each block before its task's deadline, inside free slots") |
| `check` | `check_plan`: it drafts blocks and must call the checker until it returns `ok` |
| `subagent` | `plan_day`: the planner subagent (own prompt and loop, `find_free_slots` + `check_plan`) builds the plan; code re-checks it on hand-back |

## Controls (held constant)

- Same model (`gemini-3.5-flash`), same API settings, same skill text.
- Same synthetic data, reset before every run (`data/make_data.py`), same simulated time
  (Tue 2026-11-17 18:00).
- Same prompts and days in every condition.
- Every pending action is declined, so no run changes the data for the next one.
- Each condition × case is run several times, and runs are interleaved by repeat to spread
  provider-side variation (load, rate limits) across conditions.

## Cases (days with different difficulty)

| Case | Day | Why |
|---|---|---|
| B1 | Wed 11-18 | Tight: a meeting conflict, a task due before work starts, a real 1.25 h shortfall |
| B5 | Wed 11-18 | Same day, but the plan must also be booked (booking requests are checked too) |
| B6 | Sat 11-21 | No meetings: an easy control |
| To add | Thu 11-19, Tue 11-24 | A heavy coursework day (HW4) and the Marist modified-schedule day |

## Metrics (all computed by code from the answer and the trace)

| Metric | Definition |
|---|---|
| Violation rate | Rule violations ÷ plan blocks (from the answer and from `create_event` requests) |
| Zero-violation plans | Share of runs whose plan has no violation |
| Violations by rule | after_deadline, outside_work_day, overlaps_event, unknown_task |
| False shortfall claims | Reported shortfalls that are wrong by more than 0.25 h or do not exist |
| Missed shortfalls | Real (unavoidable) shortfalls not reported |
| Top-3 accuracy | Share of runs with the correct top three in order (should not change) |
| Cost | LLM calls, tokens (input, output, thinking), USD, wall time per run |

## Procedure

```bash
.venv/bin/python -m eval.experiment --cases B1 B5 B6 --modes prompt check subagent --repeats 3
.venv/bin/python -m eval.experiment --summarize eval/experiment-<time>.json
```

3 cases × 3 conditions × 3 repeats = 27 runs, about $1.40 at the observed prices
(B1 about $0.04 per run, B5 about $0.08). Five repeats (45 runs) would be about $2.30.
Results, with a trace ID for every run, are saved after each run.

## Analysis

- Compare violation rates and zero-violation shares per condition; report counts, not only
  percentages, because the sample is small.
- Read the traces of every run that still has a violation in `check` or `subagent` to see
  where it came from (ignored the checker, gave up after the step limit, or the guard fixed it).
- Report the cost of each condition next to its accuracy, so the trade-off is visible.

## Threats to validity

- Small sample (one model, a few days, synthetic data built by hand).
- The grader reads plans from text; a plan written in an unexpected format could be missed.
  Its parser has unit tests, and failed runs are read by hand.
- Provider variation: Gemini returned 503 errors on some days; failed runs are kept and reported.
