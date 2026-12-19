# Routing rules (R1, R2, R3 in detail)

## The turn starts with main-assistant

1. Titular writes a request.
2. The first tool call of the turn is `Skill(main-assistant)`. Not Read, not
   Bash, not a connector. The guard hook denies anything else.
3. `main-assistant` runs `/open-run`, triages, asks one round of questions
   if any, delegates, asks one round of approvals if any, consolidates, runs
   `/close-run`, and reports in three lines (`Done:` / `Recorded:` / `Needs you:`).

Exceptions:
- The prompt itself is a skill invocation (`/<skill> ...`). The guard treats
  it as "a skill is running" for that turn. This is how recurring tasks run
  (`claude -p "/<skill> <args>"`) and how the titular can call a
  specific skill directly.
- A reply with no tool use (a plain answer, a clarifying question). Not logged.
- The prompt starts with `!direct`. The titular asked not to route this turn:
  tools run without `main-assistant`, no run protocol, no log line. Edits under
  `.claude/skills/` and `tasks/` and `git commit`/`git push` stay guarded, so
  structural changes and commits still go through their skills.
- The prompt starts with `!maintenance`. The guard is off for this turn only
  (the per-turn form of `ASSISTANT_GUARD=off`), for boilerplate maintenance:
  rules, hooks, templates, system skills. Never for operational work.

The prefix must be the first word of the prompt (case-insensitive); anywhere
else it is plain text. The next prompt returns to the default.

## Delegation contract

`main-assistant` delegates `<prefix>-*` skills with the Agent tool:

- `subagent_type: worker` (defined in `.claude/agents/worker.md`)
- `model` and `effort`: copied from the target skill's frontmatter. The
  policy in `config/model-policy.yaml` is used by `manage-skill` to pick
  them; at run time the frontmatter is the single source.
- Items that share a role run one after another; independent items of
  different roles run in parallel in one message.
- Prompt shape (verbatim fields, so the worker can parse them):

```
Load and follow the skill /<skill-name>.
task_id: <skill>-<YYYYMMDD>-<HHMM>-<slug>
trigger: chat
request: <the titular's request, verbatim, for this item>
context: <pointers: ops/contexts/<role>.md, relevant links, prior decisions>
constraints: top_level=false (checkpoint commits only, .claude/rules/autonomy.md);
no approval-level action without an Approved-by-titular line in the request:
prepare it and return it in pending_approvals; return one of the result blocks below.
```

- Result blocks the worker returns (first line is the marker):
  - `RESULT:` followed by what was done, the plan with each step's level and
    outcome, what was recorded (with the log `task_id`), assumptions made,
    `pending_approvals` (prepared actions waiting for an OK), `deliverables`
    (key outputs for the registry, `.claude/rules/data.md` § Deliverables
    rows; main-assistant's close-run registers them), and what still
    depends on the titular, and `automation_hint` when the run repeats a
    process that could have a trigger (`.claude/rules/agents.md`). Exact shape in `.claude/agents/worker.md`.
  - `NEEDS_INPUT:` followed by one question, only when the answer changes the
    whole plan (`.claude/rules/autonomy.md`). The worker has not closed the
    run. main-assistant asks the titular and re-delegates with the same
    `task_id` and the answer appended to `context`.
  - `RE-DELEGATE: <skill-name>` followed by why. main-assistant delegates to
    that skill with a new `task_id`; the skill that did the work gets the log line.

System skills run inline via `Skill(...)` because they need
`AskUserQuestion`: `manage-skill`, `manage-task`, `manage-agent`,
`record-decision`, `process-inbox`, `sync-mirror`, `setup-assistant`,
`digest`, `sync-template`, `sync-antigravity`.

## When nothing covers the request

1. `main-assistant` lists `.claude/skills/<prefix>-*` and matches by
   description. Also consider skills that are installed outside this
   repository (user or plugin skills): they count as coverage, and the
   matching role skill indexes them instead of duplicating them.
2. No match: call `manage-skill` (inline). It creates or extends a role skill
   and, when the request is a specific repeatable procedure, a function
   skill. It asks the intake questions (model/effort, data model, storage,
   dashboard).
3. Delegate to the new skill in the same turn.

A request for an agent or an automation goes to `manage-agent`, which calls
`manage-skill` itself when the process has no skill yet.

## Hooks that enforce this

| Hook | Event | Effect |
|---|---|---|
| `session-start.sh` | SessionStart | Clears guard state on startup/clear; injects config summary and the R1/R2 reminder |
| `inject-rules.sh` | UserPromptSubmit | Resets the per-turn skill list (a subagent report or a background-task notice is not a new turn: it leaves the list as is); records `/<skill>` prompts that match an existing skill folder, and the `!direct` / `!maintenance` prefixes |
| `mark-skill.sh` | PostToolUse(Skill) | Records the invoked skill |
| `approval-mark.py` | PostToolUse(AskUserQuestion) | Writes a short-lived approval token when the titular answers `Approve` to a `[gate:<task_id>]` question (R10) |
| `antigravity-sync.py` | SessionStart, PostToolUse(Write/Edit/Bash), PreToolUse(Bash) | Regenerates `AGENTS.md` and `.agents/` (`scripts/sync-antigravity.py`) at session start and when `CLAUDE.md`, `.claude/rules/` or `templates/antigravity/adapter.md` change; stages them at every `git commit` in this repository; after an edit of a `SKILL.md`, reports a description over the limit (`skills.md` § Description). Never blocks |
| `route-guard.sh` | PreToolUse(everything but Skill) | Denies until a skill ran this turn (skipped under `!direct` and inside subagents); denies Write/Edit under `.claude/skills/`, `tasks/` and `agents/` unless `manage-skill`/`manage-task`/`manage-agent` ran; in the assistant repo allows git commit/push to the protocol skills, or as checkpoints from any running skill on a non-ops branch (never pushed to the ops branch, never forced); in code repos allows them to a running skill with a fresh `[gate]` approval, on a non-protected branch, never forced (`code_repo_git`); everything skipped under `!maintenance` |

State file: `${TMPDIR:-/tmp}/ai-native-assistant/<session_id>.state`.
`ASSISTANT_GUARD=off` bypasses the guard for the session and `!maintenance`
for one turn (boilerplate maintenance only).
