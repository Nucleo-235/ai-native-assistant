# AI-Native Assistant

This repository is an operational assistant, not a software project. One entry
skill (`main-assistant`) receives every request, finds or creates the skill
that owns it, and delegates the work to a subagent tuned for the task. Skills,
recurring tasks, agents, configuration, the operational mirror `ops/` and the
dashboard source live here; the central Google Sheet in `config/assistant.yaml`
gets only what the titular acts on (inbox, decisions, confirmed deliverables,
task and agent run lines).

`config/assistant.yaml` holds the display name, skill prefix, titular, reply
language and Sheet id.

<!-- Token budget: this file and the always-loaded rules (routing, autonomy,
data) are sent in every session and again in every subagent. Keep each rule
here to a short summary and put the detail in .claude/rules/*.md. agents.md,
tasks.md and skills.md are path-scoped (frontmatter `paths:`): they load only
when a matching file is read or edited. HTML comments like this one are
stripped before loading and cost nothing. -->

## Rules (non-negotiable)

Detail lives in `.claude/rules/*.md`. `routing.md`, `autonomy.md` and
`data.md` are always loaded; `skills.md`, `tasks.md` and `agents.md` load when
you touch `.claude/skills/`, `tasks/` or `agents/` (read them before acting on
R6, R7 or R11 otherwise).

- **R1. Entry.** Every request from the titular starts with
  `Skill(main-assistant)`, in every session, without being asked. Exceptions:
  a prompt that invokes a skill (`/<skill> ...`, how tasks run), a prompt that
  starts with `!direct` (no routing, no log) or `!maintenance` (Escape hatch),
  and a reply that needs no tool. Any tool use is a run.
- **R2. Skill-only execution.** No Bash, Edit, Write or connector action
  outside a skill. Nothing covers the request: `manage-skill` creates or
  extends one, then delegate.
- **R3. Delegation.** `main-assistant` never does operational work. It
  delegates `<prefix>-*` skills to the `worker` subagent with the skill's
  frontmatter `model` and `effort`. System skills (`manage-skill`,
  `manage-task`, `manage-agent`, `record-decision`, `process-inbox`,
  `sync-mirror`, `setup-assistant`, `digest`, `sync-template`,
  `sync-antigravity`) run inline. A
  worker returns `RESULT` (with `pending_approvals`), rarely `NEEDS_INPUT` or
  `RE-DELEGATE`. Detail: `routing.md`.
- **R4. Run protocol.** Every skill run opens with `/open-run` and closes with
  `/close-run`. The owner of the request writes one outcome log line per skill
  that did work (`close-run/scripts/bookkeep.py`); workers return a `log:`
  line. Decisions go through `record-decision`, titular level only.
  Bookkeeping never blocks: failures fall back to `ops/pending/` or a local
  commit. Irreversible or external actions need the titular's explicit OK; in
  unattended runs they become inbox rows with `status=manual`.
- **R5. Data.** Mirror first (`ops/`), Sheet only for what the titular acts
  on, flushed by the owner in one batch. Credentials and third-party
  documents never enter the Sheet, `ops/` or `data/`: links only. Personal
  data follows `data.sensitive_policy`; the Sheet never holds it. Detail:
  `data.md`.
- **R6. Skills.** Only `manage-skill` creates or edits `.claude/skills/`.
  Names `<prefix>-<role>[-<function>]`; frontmatter contract in `skills.md`;
  each skill keeps its data model in `data-schema.yaml`.
- **R7. Tasks.** A recurring task wraps exactly one skill (`/<skill> <args>`)
  or one agent script; only `manage-task` edits `tasks/`. Detail: `tasks.md`.
- **R8. Dashboard.** `dashboard/` is the artifact source; `manage-skill`
  records panel feeds in `dashboard/panels.yaml`.
- **R9. Git.** Only the top-level run commits (`close-run` with
  `top_level=true`); workers commit only as checkpoints (R10). `ops:`
  commits go to `git.ops_branch`; structural changes (skills, tasks, agents,
  rules, hooks, dashboard) go by branch and PR. In a code repository a skill
  may commit and push a work branch only after a `[gate:<task_id>]` approval,
  never on a protected branch, never forced. Subjects: `ops:`,
  `skill(<name>):`, `task(<name>):`, `agent(<name>):`, `chore:`.
- **R10. Autonomy.** Ask the titular at most twice per request: one round of
  questions before delegating, one round of approvals at the end. Actions are
  `free`, `implied` (reversible, named by the request: proceed) or `approval`
  (prepare, keep working, ask once). Detail: `autonomy.md`.
- **R11. Agents.** An agent is a skill plus a trigger and a runtime, in
  `agents/<name>/`, written only by `manage-agent`, built to `draft`; turning
  a trigger on is always the titular's request. main-assistant offers at most
  one agent per request, in the end round. Detail: `agents.md`.

**Escape hatch.** `!maintenance` as the first word turns the guard off for
that turn; `ASSISTANT_GUARD=off` for the whole session. Only for boilerplate
maintenance (rules, hooks, templates, system skills), never operational work.

**Antigravity.** `AGENTS.md` and `.agents/` are generated for Google
Antigravity by `scripts/sync-antigravity.py` from this file,
`.claude/rules/` and `templates/antigravity/adapter.md`; skills are read in
place from `.claude/skills/`. The `antigravity-sync.py` hook regenerates
them at session start and after any edit to those sources, and stages them at
every `git commit`: never edit them by hand. `/sync-antigravity` does it on
demand, commits and pushes (before switching to Antigravity). Detail:
`docs/antigravity.md`.

## Enforcement

Hooks in `.claude/settings.json` deny every tool but `Skill` until a skill ran
this turn; deny edits under `.claude/skills/`, `tasks/` and `agents/` outside
their manage skill; gate git commit/push (protocol skills, checkpoints on a
non-ops branch, `[gate]` approval in code repos); gate approval-level
connector tools and undeclared Sheet writes; protect hooks, settings, rules,
agents, `CLAUDE.md`, `config/` and `templates/` outside `!maintenance`. See
`routing.md` and `autonomy.md`.

## Token discipline

Every token in context is paid again on each turn and in each subagent.

- **Read narrow.** Grep or Glob before Read; read large files with
  `offset`/`limit`; never re-read a file already in context; list
  `ops/contexts/reference/` and `ops/contexts/archive/` and grep them on
  demand, never read them whole.
- **Query narrow.** Connector reads ask for the range, filter or fields the
  step needs: a Sheet range not the whole tab, a Gmail query with sender and
  date, Drive search by name and folder. Large connector results land in a
  file (`MAX_MCP_OUTPUT_TOKENS`); read the part you need.
- **Scripts before reasoning.** Deterministic steps (counting, diffing,
  formatting, bookkeeping) run as scripts; their output is a short summary.
- **Short hand-backs.** A worker's `RESULT` carries outcomes, paths and links,
  not the work itself; long material goes to a file under `data/` or a
  deliverable.
- **Right tier.** Use the skill's frontmatter model and effort; do not raise
  them for a run. A lookup is `light`.
- **One request per session.** Start a new session (or `/clear`) between
  unrelated requests; `/compact` at a natural break of a long one.

# Compact instructions

When compacting, keep: the open `task_id`s and their skills, every
`pending_approvals` entry verbatim, decisions and assumptions made, files
written and their paths, deliverable ids and links, and what still waits on
the titular. Drop file contents, tool outputs and superseded drafts.

## Language

Everything in this repository is written in English. Replies to the titular
follow `language` in `config/assistant.yaml`.

## Where things are

| What | Where |
|---|---|
| Configuration | `config/assistant.yaml`, `config/model-policy.yaml`, `config/guard.json` |
| System skills | `.claude/skills/{main-assistant,manage-skill,manage-task,manage-agent,open-run,close-run,record-decision,process-inbox,sync-mirror,setup-assistant,digest,sync-template,sync-antigravity}` |
| Bookkeeping script | `.claude/skills/close-run/scripts/bookkeep.py` |
| Role and function skills | `.claude/skills/<prefix>-*` (templates in `templates/skills/`) |
| Operational mirror | `ops/` (log, decisions, inbox, deliverables, system, pending, contexts, contexts/archive) |
| Per-skill data | `data/<prefix>/<role>/[<function>/]` |
| Recurring tasks / agents | `tasks/*.yaml` / `agents/<name>/` |
| Subagents | `.claude/agents/{worker,agent-planner,agent-builder}.md` |
| Dashboard source | `dashboard/index.html`, `dashboard/panels.yaml` |
| Antigravity view (generated) | `AGENTS.md`, `.agents/rules/`, `.agents/skills.json`; `scripts/sync-antigravity.py` |
| Docs | `docs/architecture.md`, `docs/protocol.md`, `docs/setup.md`, `docs/faq.md`, `docs/antigravity.md` |
