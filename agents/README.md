# agents/

Agents of this assistant (rule R11, `.claude/rules/agents.md`). An agent is one
skill (the standard process) plus one trigger plus one runtime: it runs without
the titular starting it.

These are **not** Claude Code subagents. Subagents (`worker`, `agent-planner`,
`agent-builder`) live in `.claude/agents/` and are how the assistant delegates
work inside a session. The folders here are what the assistant delivers: things
that run on a schedule, a poll or an event.

## Layout

```
agents/
  README.md
  _lib/runlog.py            shared helper: writes one log line or an inbox row
  <name>/
    agent.yaml              the definition (shape: templates/agents/agent.yaml)
    plan.md                 alternatives compared, the one chosen, the build spec
    scripts/run.py          only for hybrid and deterministic modes
```

The list of agents is the filesystem: every `agents/*/agent.yaml`. There is no
registry file. List them with
`python3 .claude/skills/manage-agent/scripts/validate.py --list`.

## Who writes here

Only `/manage-agent` (and the `agent-planner` and `agent-builder` subagents it
delegates to). The route guard denies edits under `agents/` otherwise. The
trigger itself is a task in `tasks/<task>.yaml` (`manage-task`); the process is
a function skill in `.claude/skills/` (`manage-skill`).

## Rules in one breath

- Agents are built to status `draft`; turning the trigger on is a separate request.
- Scripts never take approval-level actions: they queue an inbox row, `status=manual`.
- Credentials are named in `agent.yaml`, read from the environment, never stored.

Full contract: `.claude/rules/agents.md`.
