# Architecture

## One sentence

The titular talks to `main-assistant`; it routes every request to a skill in
`.claude/skills/<prefix>-*`, delegates the run to a `worker` subagent with the
skill's model and effort, and every run leaves one line in the central Sheet
and in `ops/`.

## Layers

```
 titular ──chat──▶ main-assistant ──Agent(worker, model, effort)──▶ <prefix>-<role>[-<function>]
    │                   │  inline                                        │
    │                   ├─▶ manage-skill / manage-task / record-decision  │ open-run … close-run
    │                   │                                                │
 agents/<name> ─ skill + trigger ─▶ tasks/*.yaml  (manage-agent)         │
 tasks/*.yaml ──claude -p "/<skill>"────────────────────────────────────▶┘
                                                                         │
                    ┌────────────────────────────────────────────────────┤
                    ▼                                                    ▼
          Google Sheet (log, decisions, inbox, deliverables, ...)  ops/ mirror + data/
                    ▲                                                    │
                    └──────────────── sync-mirror ───────────────────────┘
                    ▼
            dashboard artifact (reads the Sheet; inbox form writes to it)
```

1. **Entry.** Chat goes through `main-assistant` (rule R1). A recurring task
   invokes its skill directly (`/<skill> <args>`), which the guard accepts
   because the prompt names an existing skill.
2. **Protocol.** `open-run` loads config, `ops/system.yaml`, the shared and
   role contexts and the skill's `data-schema.yaml`; it never calls the
   Sheet. A worker's `close-run` keeps only learnings and decisions that
   pass their bar and returns a `log:` line. The owner of the request
   (main-assistant, a task run, a directly invoked skill) writes one outcome
   line per skill, the deliverables and the inbox candidates with one
   `bookkeep.py write`, flushes the queue to the Sheet in one batch
   (`bookkeep.py plan` / `done`) and commits. `/digest` reads the mirror
   into a weekly summary.
3. **Skills.** Role skills hold the general context of a function and index
   their function skills and any pre-existing skills. Function skills hold one
   procedure. Only `manage-skill` writes them; it asks for the model tier, the
   data model (entities and fields), where each entity lives and whether the
   skill feeds the dashboard. The answers become frontmatter `metadata` and
   `data-schema.yaml`.
4. **Delegation.** `main-assistant` calls the Agent tool with
   `subagent_type: worker` and the per-invocation `model`/`effort` from the
   skill's frontmatter. The worker returns `RESULT`, `NEEDS_INPUT` or
   `RE-DELEGATE`. System skills that need to ask the titular run inline.
5. **Storage.** The Sheet is the live view people can open without Claude;
   `ops/` is the committed history and the offline fallback; `data/` (or a
   skill's own Sheet or Drive folder) holds what each skill produces, in the
   shape its `data-schema.yaml` fixes. The schema of the central Sheet never
   changes.
6. **Tasks.** `tasks/<name>.yaml` names one skill and a cadence;
   `manage-task` renders a launchd job, a GitHub Actions workflow or the text
   for a cloud scheduled task. Cloud runs have the account's connectors; local
   headless runs (launchd, CI) are mirror-first and the next
   chat run flushes them to the Sheet. A task that belongs to an agent may run
   one script instead of a skill prompt.
7. **Dashboard.** `dashboard/index.html` is published once as a Claude
   artifact and reads the Sheet live. `dashboard/panels.yaml` lists extra
   panels per skill; `sync-mirror` flags when a republish is due.
8. **Agents.** An agent is one skill, one trigger and one runtime, kept in
   `agents/<name>/` (`agent.yaml`, `plan.md`, `scripts/`). Only the system
   skill `manage-agent` writes there. It runs inline, asks the intake
   question, has the `agent-planner` subagent compare at least two plans (AI-
   full and deterministic-first), lets the titular pick, and has the
   `agent-builder` subagent build the pick: a function skill (via
   `manage-skill`), a task (via `manage-task`) and, in `hybrid` and
   `deterministic` modes, scripts that log with `agents/_lib/runlog.py`. It
   builds to `draft`; the titular turns the trigger on. An agent may live in
another system (`runner: external`): the repository keeps its source and
`INSTALL.md`, and the titular installs it. Running agents get a scorecard and
review flags (generated `agents` tab, Agents section of the dashboard).
9. **Guard.** Four hooks enforce R1, R2, R6, R7, R9 and R11 mechanically. The
   guard is per turn: each user prompt resets it, each `Skill` call opens it.

## Why these choices

- **Repo as source of truth for behaviour, Sheet for live data.** Skills,
  tasks and the dashboard are code and benefit from history, diffs and
  templates. Log, decisions and inbox are rows people and the dashboard read
  live.
- **No skills registry tab.** The list of skills is the filesystem.
  `sync-mirror` writes generated `skills` and `agents` tabs only so the
  dashboard can show them. The one registry kept as data is `deliverables`:
  key outputs (artifacts, documents, decks) the titular looks up again by a
  short stable id, one row per deliverable, written by `close-run`.
- **Model and effort per skill.** Most operational work does not need the
  largest model. The skill declares what it needs once; the orchestrator
  applies it on every delegation.
- **Two plans before any agent.** AI-full is fast to build and costs tokens
  on every run. Deterministic-first costs more to build and needs its own
  credentials, since scripts cannot use the account's connectors. The titular
  picks with both in front of them.
- **Hooks, not just instructions.** "Always go through the assistant" holds
  only if the harness refuses the alternative.
- **One log line per run.** Reporting, the dashboard and the "was it worth
  it" question all come from the same row.

## Portability

Nothing in `.claude/skills/` of the template names a company or a person.
Installation-specific values live in `config/assistant.yaml`, the `system`
tab and `ops/`. Another person creates a repo from the template and runs
`/setup-assistant`.
