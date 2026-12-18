# AI-Native Assistant

This repository is an operational assistant, not a software project. One entry
skill (`main-assistant`) receives every request, finds or creates the skill
that owns it, and delegates the work to a subagent tuned for the task. Skills,
recurring tasks, agents (a skill plus a trigger), configuration, the operational mirror and the dashboard source
live here under version control. Live data (log, decisions, inbox, system, key deliverables)
lives in the central Google Sheet named in `config/assistant.yaml`.

Read `config/assistant.yaml` first: it holds the assistant's display name, the
skill prefix, the titular, the response language and the Sheet id.

## Rules (non-negotiable)

Detail for each rule lives in `.claude/rules/*.md` (loaded automatically).

**R1. Entry.** Every request from the titular starts with `Skill(main-assistant)`.
This holds in every session in this repository without the titular asking.
Exceptions: a prompt that itself invokes a skill (`/<skill> ...`), which is
how recurring tasks run, and a prompt that starts with `!direct` (no routing,
no log for that turn) or `!maintenance` (see Escape hatch). A reply that needs no tool (a plain question,
a clarification) may be answered directly and is not logged. Any tool use is a
run and is logged.

**R2. Skill-only execution.** No Bash, Edit, Write or connector action happens
outside a skill. If no skill covers the request, `main-assistant` calls
`manage-skill` to create or extend one, then delegates. One-off requests still
run inside a skill (the role skill, if nothing more specific fits).

**R3. Delegation.** `main-assistant` never does operational work itself. It
delegates `<prefix>-*` skills to the `worker` subagent with the `model` and
`effort` declared in that skill's frontmatter. System skills (`manage-skill`,
`manage-task`, `manage-agent`, `record-decision`, `process-inbox`,
`sync-mirror`, `setup-assistant`, `digest`, `sync-template`) run inline, because they ask the titular
questions and subagents cannot. `manage-agent` delegates planning and building
to the `agent-planner` and `agent-builder` subagents. A worker plans its run, does every step it may take alone,
prepares the ones that need approval and returns them in `pending_approvals`
inside `RESULT`. It returns `NEEDS_INPUT: <question>` only when the answer
changes the whole plan, or `RE-DELEGATE: <skill>`; main-assistant handles all
three.

**R4. Run protocol.** Every skill run opens with `/open-run` and closes with
`/close-run`. The log answers "what changed for the titular": the owner of
the request (main-assistant in chat, a task run, a skill invoked directly)
writes one outcome line per skill that did work, with the next step; workers
write none and return a `log:` line. main-assistant generates the
`task_id` and passes it to the worker; a worker that returns `NEEDS_INPUT` does
not close the run. Decisions are recorded with `record-decision`, only at the
titular's level (project implementation choices stay in the project's own
decision log). Bookkeeping is written by `close-run/scripts/bookkeep.py`. The
log lives in `ops/log/`; the Sheet only gets inbox rows, decisions, confirmed
deliverables and task/agent run lines, flushed by the owner in one batch. Recording
never blocks the work: a log, mirror, decision or commit write that is denied
or fails falls back (`ops/pending/`, local commit) and the run goes on without
asking. Irreversible or external actions need the titular's explicit OK; in
unattended runs they become inbox items with `status=manual` and a
ready-to-paste prompt.

**R5. Data.** Mirror first, Sheet only for what the titular acts on: every
write lands in `ops/`; inbox rows, decisions, confirmed deliverables and
task/agent run lines also go to `ops/pending/`, and the owner's `close-run`
(or `sync-mirror`) flushes that queue in one batch; what fails stays queued. Credentials and third-party documents never
enter the Sheet, `ops/` or `data/`; only links do. Personal data follows
`data.sensitive_policy`: `link-only` (default) keeps it out everywhere;
`private-repo` allows it in `ops/contexts/` and repo-stored `data/` when the
repository is private to the titular. The Sheet never holds it.

**R6. Skills.** Only `manage-skill` creates or edits files under
`.claude/skills/`. Names are `<prefix>-<role>` (role skill) or
`<prefix>-<role>-<function>` (function skill). The frontmatter contract in
`.claude/rules/skills.md` is mandatory. Each skill keeps its data model in its
own `data-schema.yaml`. A skill may belong to an agent (`metadata.agent`).

**R7. Tasks.** A recurring task is a wrapper for exactly one skill or, when it
belongs to an agent in `hybrid` or `deterministic` mode, for exactly one script
under `agents/<name>/scripts/`. A skill prompt is `/<skill> <args>` and nothing else (the guard also accepts an `Execute` prefix, but only the bare slash form expands the skill in `claude -p`). Tasks are defined in
`tasks/<name>.yaml` and only `manage-task` edits them. Task runs log
`trigger=task` and skip `main-assistant`, but the skill still runs the protocol.

**R8. Dashboard.** `dashboard/` is the source of the dashboard artifact.
`manage-skill` asks whether a new or updated skill feeds a panel and records the
answer in `dashboard/panels.yaml`.

**R9. Git.** Only the top-level run commits, through `close-run` with
`top_level=true`: main-assistant's own close in chat, a task run's close, or
the close of a system skill the titular invoked directly (`/sync-mirror`,
`/manage-task`, `/manage-agent`...). Workers and skills called inline by another run pass
`top_level=false`; they commit only as checkpoints (R10).
These limits apply to the assistant's own repository. In a code repository
the assistant works on (any other git repo, e.g. a Salesforce or app repo),
a running skill may commit and push a work branch once the titular approved
it with a `[gate:<task_id>]` question; never on a protected branch
(`main`, `master`...), never forced (`config/guard.json` `code_repo_git`).
Commit subjects: `ops: ...`, `skill(<name>): ...`, `task(<name>): ...`,
`agent(<name>): ...`, `chore: ...`. Two kinds of change, two paths: **operational** commits
(`ops:`, `chore(setup):`) are pushed by `close-run` straight to
`git.ops_branch` when `git.auto_push` is true, so cloud and task runs keep
their history; **structural** changes (skills, tasks, agents, rules, hooks,
dashboard source) follow `git.structural_changes`, by default a branch and a
pull request opened by `manage-skill`, `manage-task` or `manage-agent`.

**R10. Autonomy.** The titular is asked at most twice per request: one round
of questions before delegating, one round of approvals at the end. In between
the work runs without stopping. Actions are `free` (reads, analysis, `ops/`,
`data/`, the log), `implied` (reversible writes the request names: proceed)
or `approval` (external or irreversible: prepare, keep working, ask once).
With `git.checkpoint_commits`, any run may commit its own `ops/` and `data/`
work as it goes (`ops: wip ...`), only on a branch other than
`git.ops_branch`, never forced. Detail in `.claude/rules/autonomy.md`.

**R11. Agents.** An agent is a skill that runs without the titular starting it:
one skill (the standard process), one trigger and one runtime, kept in
`agents/<name>/`. `main-assistant` offers one when a repeating function skill
shows a trigger, at most once per request, in the end-of-run approval round;
`Later` and `Never for this skill` are honored and it never nags. Only
`manage-agent` writes under `agents/`. It plans at least two alternatives (AI-full
and deterministic-first) with a higher-tier model, the titular picks, and a
cheaper model builds the pick. The agent is built to `draft`; turning its
trigger on is a separate request from the titular, never the assistant's own
initiative. A script logs one line per run and never takes an `approval`
action: it writes an inbox row with `status=manual`. An agent may live in
another system (`runner: external`), installed by the titular from
`INSTALL.md`. Running agents are scored in the generated `agents` tab and
`ops/agents.yaml`; a flagged one (`failing`, `gate`, `promote`, `idle`) is
offered for re-planning in the same single offer slot. Detail in
`.claude/rules/agents.md`.

**Escape hatch.** A prompt that starts with `!maintenance` turns the guard
off for that turn only; `ASSISTANT_GUARD=off` in the environment turns it off
for the whole session (it must be set before Claude Code starts). Use either
only to maintain the boilerplate itself (editing rules, hooks, templates,
system skills), never for operational work.

## Enforcement

`.claude/settings.json` wires five hooks (`approval-mark.py` records titular approvals): the guard denies every tool except
`Skill` until a skill has been invoked in the current turn, and denies edits
under `.claude/skills/`, `tasks/` and `agents/` unless `manage-skill`,
`manage-task` or `manage-agent` is running, and in the assistant repository allows git commit/push only to the
protocol skills or as R10 checkpoints on a non-ops branch; in code
repositories it allows them to a running skill after a fresh `[gate:<task_id>]`
approval, on a non-protected branch, never forced. It reads the git commands
the shell line actually runs (following `cd` and `git -C`), not text inside
quotes or heredocs. Calls inside a subagent pass the first check.
It also enforces R10 (`config/guard.json`): approval-level connector tools
need a fresh `[gate:<task_id>]` approval from the titular, Sheet writes go
only to declared Sheets, and hooks, settings, rules, agents, `CLAUDE.md`,
`config/` and `templates/` change only under `!maintenance`.
A prompt starting with `!direct` opens the first check for that turn;
`!maintenance` opens all of them. See `.claude/rules/routing.md`.

## Language

Everything in this repository (skills, rules, docs, commits, log summaries) is
written in English. Replies to the titular follow `language` in
`config/assistant.yaml`.

## Where things are

| What | Where |
|---|---|
| Configuration | `config/assistant.yaml`, `config/model-policy.yaml` |
| System skills | `.claude/skills/{main-assistant,manage-skill,manage-task,manage-agent,open-run,close-run,record-decision,process-inbox,sync-mirror,setup-assistant,digest,sync-template}` |
| Bookkeeping script | `.claude/skills/close-run/scripts/bookkeep.py` (every ops/ write, the batched Sheet flush) |
| Template sync | `.claude/skills/sync-template/` (`manifest.txt`, `config/template-lock.json`) |
| Role and function skills | `.claude/skills/<prefix>-*` |
| Skill templates | `templates/skills/{role,function}/` |
| Operational mirror | `ops/` (log, decisions, inbox, deliverables, system, pending, contexts) |
| Key deliverables registry | Sheet tab `deliverables`, mirror `ops/deliverables.jsonl` (`.claude/rules/data.md` § Deliverables rows) |
| Per-skill data | `data/<prefix>/<role>/[<function>/]` |
| Recurring tasks | `tasks/*.yaml`, runners in `tasks/runners/` |
| Agents | `agents/<name>/` (`agent.yaml`, `plan.md`, `scripts/`, `external/`), helper `agents/_lib/` |
| Agent template | `templates/agents/` |
| Subagents | `.claude/agents/{worker,agent-planner,agent-builder}.md` |
| Dashboard source | `dashboard/index.html`, `dashboard/panels.yaml` |
| Sheet template | `templates/central-sheet.md` |
| Docs | `docs/architecture.md`, `docs/protocol.md`, `docs/setup.md`, `docs/faq.md` |
