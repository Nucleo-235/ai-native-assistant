---
paths:
  - "tasks/**"
  - ".claude/skills/manage-task/**"
  - ".github/workflows/task-*.yml"
---

# Recurring task rules (R7 in detail)

A task is a thin wrapper around one skill (or, for an agent, one script). It
carries no logic: the skill decides what to do, the task only decides when.

## Definition: `tasks/<name>.yaml`

```yaml
name: daily-help-tech
skill: exec-it-support-solve-help-tech-questions   # must exist in .claude/skills/
args: ""                                          # appended to the prompt
schedule: "0 9 * * 1-5"                           # cron syntax, local time
runner: launchd                                   # launchd | github-actions | cloud | manual
enabled: true
permission_mode: dontAsk
allowed_tools:
  - Skill
  - Read
  - Glob
  - Grep
  - Write
  - Edit
  - "Bash(git *)"
  - "mcp__<sheets-server>__*"                    # from sheets.mcp_server in config/assistant.yaml
cloud_task_id: null                               # filled after creating it in the app
notes: ""
agent: null            # agent name when the task belongs to an agent (agents/<name>/)
trigger:               # optional; default is {type: schedule}
  type: schedule       # schedule | poll | event
  event: ""            # event only. github-actions: the workflow event (pull_request, issues, repository_dispatch...); cloud: pull_request | release | issue | api
exec: skill            # skill | script
script: ""             # exec: script only: agents/<agent>/scripts/run.py
env: []                # exec: script only: NAMES of the secrets the script reads
```

With `exec: skill` (the default) the rendered prompt is always exactly `/<skill> <args>`. (The guard hook also accepts an `Execute ` prefix, but `claude -p` expands the skill only when the prompt starts with `/`.)

## Tasks that belong to an agent

`manage-agent` calls `manage-task` (pre-answered, no commit) to write the
task of an agent (`.claude/rules/agents.md`).

- `agent: <name>` and `args: "agent=<name>"`, so the skill reads
  `agents/<name>/agent.yaml` first.
- `exec: script` is allowed only when `agent` is set and `script` is under
  `agents/<agent>/scripts/`. The runner runs `python3 <script>` and no model.
  `env` lists the names of the secrets the script reads, never values. Not
  available on the `cloud` runner.
- `exec: skill` stays the default and the only option for `cloud`: the prompt
  is `/<skill> agent=<name> <args>`.
- An agent with `runner: external` or a `manual` trigger has no task.
- The task is written with `enabled: false`. It stays off until the titular
  turns the agent on.

## Runners

| Runner | Rendered to | Notes |
|---|---|---|
| `launchd` | `~/Library/LaunchAgents/<label>.plist` from `tasks/runners/launchd.plist.tmpl` (`exec: script`: `tasks/runners/launchd-script.plist.tmpl`) | Runs `claude -p` (or the script) from the repo directory on this Mac. Never pass `--bare` (it skips skills and CLAUDE.md). |
| `github-actions` | `.github/workflows/task-<name>.yml` from `tasks/runners/github-actions.yml.tmpl` (`exec: script`: `tasks/runners/github-actions-script.yml.tmpl`) | Needs `ANTHROPIC_API_KEY` (or OAuth token) as a repository secret; a script run needs only the secrets named in `env`. |
| `cloud` | Printed prompt from `tasks/runners/cloud-task.prompt.tmpl` | Triggers: a schedule (at most once an hour), a GitHub event (pull request, release, issue) or an API call that fires the task. Cloud scheduled tasks cannot be stored in the repo; the titular creates it with `/schedule` and pastes the id into `cloud_task_id`, or, where the session offers a tool for it, `manage-task` creates it after the titular confirms. The run clones the repository, so skills, rules and hooks load; its `ops:` commit is pushed to `git.ops_branch` by `close-run`. |
| `manual` | Nothing | The titular runs `claude -p "/<skill> <args>"` (or types `/<skill> <args>` in a session) by hand. |

A task picks its runner per case: a task that needs this Mac (local files, a
local browser) uses `launchd`; one that only needs the repository and the
connectors uses `cloud` or `github-actions`. Mixing runners across tasks is
expected.

## Behaviour of a task run

- The prompt invokes the skill directly, so `main-assistant` is skipped and
  the guard opens for the turn.
- The skill still runs `/open-run` and `/close-run`, logs `trigger=task`, and
  commits once at `close-run` (it is the top-level run).
- Every run is mirror-first: writes land in `ops/` and `ops/pending/`. A
  cloud run has the account's connectors, so its close-run flushes them in
  one batch. Local headless runs (launchd, CI) usually have no connector:
  the queue waits for the next connected owner close or `sync-mirror`.
- Nobody can approve an irreversible or external action in a task run. The
  skill records it in `inbox` with `status=manual` and a ready prompt, and
  stops there.
- A script run (`exec: script`) writes its one log line with
  `agents/_lib/runlog.py`, mirror-first, `model=none`.

## Who may change tasks

Only `manage-task`: it validates the skill exists, writes the YAML, renders
the runner, loads it (launchd) or prints the instructions (cloud), and
commits with `task(<name>): ...`.
