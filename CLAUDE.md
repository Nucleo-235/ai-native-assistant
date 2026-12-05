# AI-Native Assistant

This repository is an operational assistant, not a software project. One entry
skill (`main-assistant`) receives every request, finds or creates the skill
that owns it, and delegates the work to a subagent tuned for the task. Skills,
recurring tasks, configuration, the operational mirror and the dashboard source
live here under version control. Live data (log, decisions, inbox, system)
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
`manage-task`, `record-decision`, `process-inbox`, `sync-mirror`,
`setup-assistant`) run inline, because they ask the titular questions and
subagents cannot. A worker may return `NEEDS_INPUT: <question>` or
`RE-DELEGATE: <skill>`; main-assistant handles both.

**R4. Run protocol.** Every skill run opens with `/open-run` and closes with
`/close-run`. Exactly one log line per `task_id`. main-assistant generates the
`task_id` and passes it to the worker; a worker that returns `NEEDS_INPUT` does
not close the run. Decisions are recorded with `record-decision`. Irreversible
or external actions need the titular's explicit OK; in unattended runs they
become inbox items with `status=manual` and a ready-to-paste prompt.

**R5. Data.** Sheet first, `ops/` mirror second. A Sheet write that fails goes
to `ops/pending/` with `pending_sync=true` and is flushed by the next
`open-run` or `sync-mirror`. Credentials and third-party documents never
enter the Sheet, `ops/` or `data/`; only links do. Personal data follows
`data.sensitive_policy`: `link-only` (default) keeps it out everywhere;
`private-repo` allows it in `ops/contexts/` and repo-stored `data/` when the
repository is private to the titular. The Sheet never holds it.

**R6. Skills.** Only `manage-skill` creates or edits files under
`.claude/skills/`. Names are `<prefix>-<role>` (role skill) or
`<prefix>-<role>-<function>` (function skill). The frontmatter contract in
`.claude/rules/skills.md` is mandatory. Each skill keeps its data model in its
own `data-schema.yaml`.

**R7. Tasks.** A recurring task is a wrapper for exactly one skill. Its prompt
is `/<skill> <args>` and nothing else (the guard also accepts an `Execute` prefix, but only the bare slash form expands the skill in `claude -p`). Tasks are defined in
`tasks/<name>.yaml` and only `manage-task` edits them. Task runs log
`trigger=task` and skip `main-assistant`, but the skill still runs the protocol.

**R8. Dashboard.** `dashboard/` is the source of the dashboard artifact.
`manage-skill` asks whether a new or updated skill feeds a panel and records the
answer in `dashboard/panels.yaml`.

**R9. Git.** Only the top-level run commits, through `close-run` with
`top_level=true`: main-assistant's own close in chat, a task run's close, or
the close of a system skill the titular invoked directly (`/sync-mirror`,
`/manage-task`...). Workers and skills called inline by another run pass
`top_level=false` and never commit.
Commit subjects: `ops: ...`, `skill(<name>): ...`, `task(<name>): ...`,
`chore: ...`. Two kinds of change, two paths: **operational** commits
(`ops:`, `chore(setup):`) are pushed by `close-run` straight to
`git.ops_branch` when `git.auto_push` is true, so cloud and task runs keep
their history; **structural** changes (skills, tasks, rules, hooks, dashboard
source) follow `git.structural_changes`, by default a branch and a pull
request opened by `manage-skill` or `manage-task`.

**Escape hatch.** A prompt that starts with `!maintenance` turns the guard
off for that turn only; `ASSISTANT_GUARD=off` in the environment turns it off
for the whole session (it must be set before Claude Code starts). Use either
only to maintain the boilerplate itself (editing rules, hooks, templates,
system skills), never for operational work.

## Enforcement

`.claude/settings.json` wires four hooks: the guard denies every tool except
`Skill` until a skill has been invoked in the current turn, and denies edits
under `.claude/skills/` and `tasks/` unless `manage-skill` or `manage-task` is
running. A prompt starting with `!direct` opens the first check for that turn;
`!maintenance` opens all of them. See `.claude/rules/routing.md`.

## Language

Everything in this repository (skills, rules, docs, commits, log summaries) is
written in English. Replies to the titular follow `language` in
`config/assistant.yaml`.

## Where things are

| What | Where |
|---|---|
| Configuration | `config/assistant.yaml`, `config/model-policy.yaml` |
| System skills | `.claude/skills/{main-assistant,manage-skill,manage-task,open-run,close-run,record-decision,process-inbox,sync-mirror,setup-assistant}` |
| Role and function skills | `.claude/skills/<prefix>-*` |
| Skill templates | `templates/skills/{role,function}/` |
| Operational mirror | `ops/` (log, decisions, inbox, system, pending, contexts) |
| Per-skill data | `data/<prefix>/<role>/[<function>/]` |
| Recurring tasks | `tasks/*.yaml`, runners in `tasks/runners/` |
| Dashboard source | `dashboard/index.html`, `dashboard/panels.yaml` |
| Sheet template | `templates/central-sheet.md` |
| Docs | `docs/architecture.md`, `docs/protocol.md`, `docs/setup.md`, `docs/faq.md` |
