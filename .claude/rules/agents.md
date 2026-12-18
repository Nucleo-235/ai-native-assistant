---
paths:
  - "agents/**"
  - "templates/agents/**"
  - ".claude/skills/manage-agent/**"
  - ".claude/agents/agent-*.md"
  - "ops/agents.yaml"
  - "ops/agent-offers.jsonl"
---

# Agent rules (R11 in detail)

An **agent** is a skill that runs without the titular starting it:

```
agent = one skill (the standard process) + one trigger + one runtime
```

No trigger, no agent: it is a skill (`manage-skill`). A schedule that runs a
skill with no design choice to make is a plain task (`manage-task`). An agent
adds the design record (which plan was chosen and why), the lifecycle, and
optionally deterministic scripts. Not to be confused with Claude Code
subagents in `.claude/agents/` (`worker`, `agent-planner`, `agent-builder`):
those are how the assistant delegates, not what it delivers.

## Layout: `agents/<name>/`

| File | What | Written by |
|---|---|---|
| `agent.yaml` | The definition (shape in `templates/agents/agent.yaml`) | `manage-agent` |
| `plan.md` | The alternatives compared, the one chosen, its build spec | `agent-planner` |
| `scripts/` | Deterministic steps (`hybrid` and `deterministic` modes) | `agent-builder` |
| `external/` | Source and `INSTALL.md` of an automation that lives in another system (`runner: external`) | `agent-builder` |

`agents/_lib/runlog.py` is the shared helper scripts use to write a log line.
Names are lowercase letters, digits and hyphens and describe cadence and job
(`weekly-ai-digest`). The list of agents is the filesystem
(`agents/*/agent.yaml`); there is no registry file. Only `manage-agent` (and
the subagents it delegates to) writes under `agents/`.

The agent's "when" is a task: `tasks/<task>.yaml`, written by
`manage-task` (`.claude/rules/tasks.md`). Two cases have no task: a
`manual` trigger and `runner: external` (§ External runners). The agent's "what" is always a
function skill, written by `manage-skill`. `manage-agent` calls both inline
and never writes their files itself.

## Modes

| Mode | What runs on the trigger | Tokens |
|---|---|---|
| `ai` | `claude -p "/<skill> agent=<name>"` | every run |
| `hybrid` | a script does every step a script can do well and calls `claude -p "/<skill> agent=<name> <args>"` only for the steps that need judgment, and only when there is work | only when there is work |
| `deterministic` | a script, no model | none |

Rules for scripts (`agents/<name>/scripts/`):

- One entrypoint (`run.py` by default), runnable as
  `python3 agents/<name>/scripts/run.py [--dry-run]`. `--dry-run` reads and
  computes but writes nothing outside stdout.
- Exactly one log line per run that did work, written with
  `agents/_lib/runlog.py` (mirror-first: `ops/log/` plus `ops/pending/`,
  `pending_sync=true`, `trigger=task`, `model=none`). In `hybrid` mode the
  skill run writes the log line, so the script writes none. An empty poll
  (nothing new) writes nothing.
- Credentials come from the environment (GitHub secrets, the local
  keychain). `agent.yaml` lists their **names** only. No secret, token or
  personal data in a script, `agent.yaml` or `plan.md` (R5).
- A script never takes an `approval` action (`.claude/rules/autonomy.md`):
  it appends an inbox row with `status=manual` and a ready prompt instead.
- Claude is called only as `claude -p "/<skill> ..."`, so the run protocol
  and the guard hold. No direct API calls to a model from a script.

## Triggers

| Type | Meaning | Runners |
|---|---|---|
| `schedule` | cron | `cloud`, `github-actions`, `launchd` |
| `poll` | cron plus a deterministic "anything new?" check against a watermark kept in `data/agents/<name>/state.json`; this is how mail, chat and Sheet "events" work, since they cannot push into the repository | same as `schedule` |
| `event` | a GitHub event, or an external system calling in | `github-actions` (any workflow event; a webhook arrives as `repository_dispatch`), `cloud` (pull request, release and issue events; an API call that fires the task) |
| `manual` | the titular runs `/<skill> agent=<name>` | none |

With `runner: external` the trigger is whatever the other system offers (a
time trigger, a form submission, a sheet edit, a record change): type
`schedule` or `event`, with `trigger.source` naming it.

Runner limits that shape a plan:

- `cloud` runs at most once an hour, always starts a Claude session and has
  the account's connectors. There the task's `exec` is always `skill`; the
  skill runs the scripts itself.
- `exec: script` (no model at all) needs `github-actions`, `launchd` or
  `manual`. Scripts have no connectors: they need their own credentials.
- `launchd` runs only while the titular's Mac is on.
- `external` runs inside another system with that system's own access (no
  repository secrets, no model), and the assistant cannot install or start
  it by itself.

## External runners (`runner: external`)

Some automations are better built where the data lives: a script project
bound to a spreadsheet or mailbox, a platform flow, a mail filter. This is
what plan C (a native feature) builds, and plan B may choose it too when the
system gives a deterministic runtime with native access.

- `agent.yaml` carries `external: {system, link, logs, installed}`. There is
  no task and `manage-task` is not called.
- `agents/<name>/external/` holds the source the repository can keep (for
  example `Code.gs`) and `INSTALL.md`: the steps to install, test and remove
  it, written for the titular. Links only, never credentials.
- Installing in the other system is done by the titular, or by a worker in an
  attended run with an approval, where a connector can do it. `manage-agent`
  never installs. When the titular says it is installed, `manage-agent` sets
  `external.installed: true`, `external.link` and the status.
- Logging: `external.logs: sheet` when the automation can append one row per
  run to the central Sheet's `log` tab (`trigger=task`, `model=none`, summary
  ending with `{"agent":"<name>","items":<n>}`); `sync-mirror` brings those
  rows into `ops/log/`. Otherwise `logs: none`, and the scorecard shows no
  runs for it.
- An external automation never takes an `approval` action on its own design:
  what would need one is prepared for review (a draft, an inbox row).

## Lifecycle (`status` in `agent.yaml`)

`draft` (built, task `enabled: false`) -> `shadow` (trigger on; every output
goes to review: `inbox`, `data/` or a draft; no write outside `ops/`,
`data/` and the central Sheet) -> `active` -> `paused` -> `retired`.

- `manage-agent` builds to `draft` and stops. Turning the trigger on
  (`shadow`, `active`) is a separate request from the titular.
- In every status, unattended runs never take `approval` actions (R4): they
  become inbox rows with `status=manual`.
- A skill invoked with `agent=<name>` reads `agents/<name>/agent.yaml` first
  and follows its `status` and `output`.

## Finding candidates (main-assistant)

The offer is cheap and never nags:

1. **Signals.** (a) The request itself states a trigger ("every Monday",
   "whenever X arrives", "toda semana", "sempre que"). (b) The log:
   `python3 .claude/skills/manage-agent/scripts/detect.py --skills <names>`
   reads `ops/log/` and reports function skills run from chat at least
   `min_runs` times in `window_days`, with the cadence it found. (c) A
   worker's `automation_hint` in `RESULT`. No model call is spent on
   detection beyond reading these.
2. **Confidence.** `trigger`: a cadence or event is clear. `repetition`: the
   skill repeats but nothing shows when. Repetition alone is a softer
   question ("is there a trigger for this?"), asked the same way.
3. **Offer.** At most one per request, in the end-of-run approval round
   (R10), after the work was delivered: `Build agent` / `Later` /
   `Never for this skill`. The answer is recorded with
   `detect.py --mark <skill> <built|later|never>` in `ops/agent-offers.jsonl`.
   `later` is asked again only after `snooze_days` and `min_runs` new runs;
   `never` is final; a skill that already has an agent is not offered.
4. A request that asks for an agent or automation outright ("automate X",
   "create an agent for Y", "run this whenever Z") goes straight to
   `manage-agent`, no offer.

Thresholds live in `config/model-policy.yaml` under `agents.detect`.

## Scorecard and review of running agents

Every agent run ends its log `summary` with
`{"agent":"<name>","items":<n handled>,"judgment":[<ids of the ai steps where judgment changed the output>]}`
(`judgment` only from skill runs). From that and the log,
`python3 .claude/skills/manage-agent/scripts/project.py` builds the
projection `ops/agents.yaml`, which `sync-mirror` writes to the generated
Sheet tab `agents` (the dashboard reads it):

`name, skill, mode, trigger, runner, status, plan, last_run, runs_30d, ok_30d, review_open, flag`

`review_open` is what waits on the titular now: inbox rows with
`source=task`, the agent's skill as `target_skill` and status `manual` or
`open`. `flag` is the review signal, first match wins:

| Flag | When | What it suggests |
|---|---|---|
| `failing` | at least 3 runs in the window and `error_rate` or more of them not `ok` | re-plan or pause |
| `gate` | mode `ai`, at least `min_runs` runs, `empty_rate` or more of them with `items` 0 | a deterministic gate in front (`hybrid`) |
| `promote:<step>` | at least `min_runs` runs reporting `judgment`, an `ai` step named in fewer than `judgment_rate` of them | that step as a script |
| `idle` | status `shadow` or `active`, older than `idle_days`, no run in `idle_days` | retire or fix the trigger |

Thresholds: `agents.review` in `config/model-policy.yaml`. A flagged agent
shares the single end-of-run offer slot with build candidates
(`detect.py` prints both; order: a trigger stated in the request, `failing`,
a log `trigger` candidate, the other flags, `repetition`). Options:
`Re-plan` / `Later` / `Never for this flag`, recorded with
`detect.py --mark agent:<name>:<flag> <replanned|later|never>`. `later` comes
back after `agents.detect.snooze_days`; `never` and `replanned` are final for
that flag (a `promote:<step>` flag is keyed with its step). A run counts
toward `promote` only when its summary carries a `judgment` list. `Re-plan` is a
`manage-agent` update that sends the evidence to the planner.

## Building (manage-agent)

1. **Intake**, one `AskUserQuestion`, only what cannot be inferred: the
   trigger, the standard process (an existing skill, one to define now, or
   free), where the output lands for review, the volume.
2. **Plan**, delegated to the `agent-planner` subagent with
   `agents.plan` model and effort (design tier). At least two real
   alternatives, in the fixed format of
   `.claude/skills/manage-agent/references/plan-format.md`:
   - **A, AI-full**: mode `ai`.
   - **B, deterministic-first**: every step is a script unless a script
     would make the result worse; each `ai` step says why. When the work is
     pure judgment, B is still different: a deterministic gate and
     collection in front of a smaller model.
   - **C**, optional: a native feature of the system involved (a mail
     filter, a Flow, a formula) when it does the job without an agent.
   Each plan states steps, runner, credentials, cost per run, build effort,
   quality compared with A, failure modes, and the review load it puts on
   the titular.
3. **Choice**, one `AskUserQuestion`. The pick also approves the skill
   intake the plan proposes (model, data, storage, dashboard), so
   `manage-skill` asks nothing more.
4. **Build**, delegated to the `agent-builder` subagent with `agents.build`
   model and effort (standard tier), from the plan's build spec. Scaffolding
   and validation are scripts (`scaffold.py`, `validate.py`).
5. One structural commit, `agent(<name>): ...`, holding the agent, its skill
   and its task (`git.structural_changes`).

Unattended runs never build an agent: the request becomes an inbox row with
`status=candidate` and `target_skill=manage-agent`.

## Token discipline

- Detection, scaffolding, validation, listing, the projection and the review
  flags are scripts.
- The planner writes its detail to `plan.md` and returns a short `PLAN:`
  block; the orchestrator does not read the file back.
- The build spec is written for the recommended plan only; if the titular
  picks another, `manage-agent` continues the same planner to add it.
- An update re-plans only when the trigger or the mode changes.
- `manage-agent`'s `SKILL.md` stays short; each branch (create, update,
  list) loads only its own reference.
