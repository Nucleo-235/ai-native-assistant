# AI-Native Assistant (boilerplate)

A GitHub template that turns a Claude Code checkout into an operational
assistant for one person (the *titular*) and one function (a head of operations, a finance lead, a
consultant's practice...). You talk to one skill, `main-assistant`. It finds
the skill that owns your request, creates one if none exists, and delegates
the work to a subagent running the right model at the right effort. Every
request leaves one outcome line per skill (what changed, what comes next) in a
Google Sheet and in this repository, and `/digest` turns a week of them into
a summary.

Nothing runs outside a skill. Nothing runs without going through the
assistant, except recurring tasks, which are thin wrappers around one skill
(or, for an agent, one script).

## What you get

| Piece | Where | What it does |
|---|---|---|
| Entry skill | `.claude/skills/main-assistant` | Triage, delegation, consolidation, three-line report |
| Skill factory | `.claude/skills/manage-skill` | Creates/updates role and function skills; asks model, data model, storage and dashboard |
| Run protocol | `.claude/skills/open-run`, `close-run`, `record-decision` | Context load; one outcome log line per skill per request, written by one script and flushed to the Sheet in one batch; decisions at the titular's level |
| Weekly summary | `.claude/skills/digest` | Waiting on you / stuck / delivered / decided, from the mirror, no model work |
| Recurring tasks | `tasks/*.yaml`, `.claude/skills/manage-task` | One skill per task, rendered to launchd, GitHub Actions or a cloud task |
| Agents | `agents/`, `.claude/skills/manage-agent` | A skill plus a trigger plus a runtime (here or in another system); two plans compared, built as a draft, turned on by you |
| Mirror and history | `ops/` | Log, decisions, inbox, key deliverables, system and contexts, committed |
| Reconciliation | `.claude/skills/sync-mirror` | Sheet <-> repo, skills projection, pending flush |
| Template sync | `.claude/skills/sync-template` | Pulls template changes into an assistant built from it (3-way merge); packages local improvements for the template |
| Antigravity | `.claude/skills/sync-antigravity`, `scripts/sync-antigravity.py` | Generates `AGENTS.md` and `.agents/` so the assistant also runs from Google Antigravity (`docs/antigravity.md`) |
| Dashboard | `dashboard/` | Artifact page over the Sheet: status, log, inbox, decisions, key deliverables, skills |
| Guard | `.claude/hooks/`, `.claude/settings.json` | Denies tools until a skill runs; protects skills and tasks |

## Quick start (10 minutes)

1. Create a repository from this template and clone it.
2. Make sure the Google Sheets connector is available in your Claude Code
   session (`/mcp`), and the Claude artifacts connector if you want the
   dashboard published from the session.
3. Open the folder in Claude Code and run:

   ```text
   /setup-assistant
   ```

   It asks for the assistant's display name, the skill prefix (for example
   `exec`), the titular, the reply language and the default storage, creates
   the central Sheet from `templates/central-sheet.md`, publishes the
   dashboard, fills `config/assistant.yaml` and writes the first log line.
4. Ask for something:

   ```text
   fill the Acme security questionnaire from last year's answers
   ```

   `main-assistant` finds no skill, calls `manage-skill`, which proposes
   `exec-compliance` (role) and `exec-compliance-answer-questionnaire` (function),
   asks four intake questions, creates them, and delegates. You get three
   lines back: `Done:` / `Recorded:` / `Needs you:`.
5. Make it recurring:

   ```text
   run exec-it-support-solve-help-tech-questions every weekday at 9
   ```

   `manage-task` writes `tasks/daily-help-tech.yaml` and loads a launchd job
   that runs `claude -p "/exec-it-support-solve-help-tech-questions"`.
6. Let it run by itself:

   ```text
   every Monday, reconcile the invoices without me
   ```

   `manage-agent` compares two plans (the skill on a schedule, or a script
   that calls Claude only when there is work), you pick, and it builds the
   agent as a draft. Nothing runs until you ask to turn it on. The assistant
   also offers this once when a skill you run from chat keeps repeating. The
   dashboard Agents section scores running agents.

## Naming

System skills have no prefix (`main-assistant`, `manage-skill`, `open-run`...).
Your skills are `<prefix>-<role>` for a role (general context of a function,
e.g. `exec-compliance`) and `<prefix>-<role>-<function>` for one procedure
(e.g. `exec-compliance-answer-questionnaire`). Claude Code does not allow `:` in
skill names, so the hyphenated form replaces `exec:compliance:answer-questionnaire`.

## Rules

`CLAUDE.md` holds the eleven rules; `.claude/rules/` holds the detail. The short
version: entry through `main-assistant`, execution only inside skills,
delegation with the skill's declared model and effort, one outcome log line
per skill per request, repo mirror first and the Sheet in one batch, skills edited only by `manage-skill`,
tasks edited only by `manage-task`, agents (a skill plus a trigger) built
only by `manage-agent` and turned on only by you, commits only by the
top-level run.

## Documentation

- `docs/architecture.md`: the pieces and how they connect
- `docs/protocol.md`: a run, step by step, with the exact data written
- `docs/setup.md`: what `setup-assistant` does and how to do it by hand
- `docs/faq.md`: renaming the assistant, headless runs, the guard, Drive
- `docs/antigravity.md`: running the assistant from Google Antigravity (generated `AGENTS.md` and `.agents/`)

## Maintaining the boilerplate itself

Start a prompt with `!maintenance` to edit rules, hooks, templates or the
dashboard source in that turn without going through a skill, or set
`ASSISTANT_GUARD=off` in the environment for the whole session. Never use
either for operational work. `!direct` skips routing for one turn but keeps
skills, tasks and commits guarded.

Assistants created from this template pull its changes with
`!maintenance /sync-template` (`.claude/skills/sync-template/`). Files the
template owns are listed in its `manifest.txt`; everything else belongs to the
assistant.
