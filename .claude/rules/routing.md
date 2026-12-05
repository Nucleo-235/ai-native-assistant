# Routing rules (R1, R2, R3 in detail)

## The turn starts with main-assistant

1. Titular writes a request.
2. The first tool call of the turn is `Skill(main-assistant)`. Not Read, not
   Bash, not a connector. The guard hook denies anything else.
3. `main-assistant` runs `/open-run`, triages, delegates, consolidates, runs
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
constraints: do not commit; do not take irreversible or external actions without
an explicit OK recorded in the request; return one of the result blocks below.
```

- Result blocks the worker returns (first line is the marker):
  - `RESULT:` followed by what was done, what was recorded (with the log
    `task_id`), and what still depends on the titular.
  - `NEEDS_INPUT:` followed by one question. The worker has not closed the
    run. main-assistant asks the titular and re-delegates with the same
    `task_id` and the answer appended to `context`.
  - `RE-DELEGATE: <skill-name>` followed by why. main-assistant delegates to
    that skill with a new `task_id` and logs the hop in its own summary.

System skills run inline via `Skill(...)` because they need
`AskUserQuestion`: `manage-skill`, `manage-task`, `record-decision`,
`process-inbox`, `sync-mirror`, `setup-assistant`.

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

## Hooks that enforce this

| Hook | Event | Effect |
|---|---|---|
| `session-start.sh` | SessionStart | Clears guard state on startup/clear; injects config summary and the R1/R2 reminder |
| `inject-rules.sh` | UserPromptSubmit | Resets the per-turn skill list; records `/<skill>` prompts that match an existing skill folder, and the `!direct` / `!maintenance` prefixes |
| `mark-skill.sh` | PostToolUse(Skill) | Records the invoked skill |
| `route-guard.sh` | PreToolUse(everything but Skill) | Denies until a skill ran this turn (skipped under `!direct`); denies Write/Edit under `.claude/skills/` and `tasks/` unless `manage-skill`/`manage-task` ran; everything skipped under `!maintenance` |

State file: `${TMPDIR:-/tmp}/ai-native-assistant/<session_id>.state`.
`ASSISTANT_GUARD=off` bypasses the guard for the session and `!maintenance`
for one turn (boilerplate maintenance only).
