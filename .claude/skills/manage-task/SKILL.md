---
name: manage-task
description: >-
  Create, update, list, disable or remove recurring tasks: a schedule that runs
  exactly one existing skill unattended (launchd on this Mac, GitHub Actions,
  a Claude cloud scheduled task, or manual). A task may belong to an agent
  (agents/<name>/) and then may run the agent's script instead of a skill, and
  its trigger may be a GitHub or external event as well as a schedule. Use when the titular says "run X
  every morning", "schedule this skill", "make this weekly", "stop the daily
  job", "what runs on a schedule?", or wants to change a task's time, runner,
  args or permissions. The only skill allowed to write under tasks/ and
  .github/workflows/task-*.yml. Not for creating or changing what a skill does
  (that is manage-skill) and not for one-off runs of a skill.
metadata:
  kind: system
  tier: standard
  dashboard: none
  requires: []
---

Run protocol: start with /open-run, end with /close-run. When main-assistant
calls this skill inline with a `task_id`, reuse that `task_id` and leave the
log line and the ops commit to main-assistant's own `/close-run`.

## Scope

Owns `tasks/<name>.yaml`, the rendered runners (`tasks/runners/out/`,
`~/Library/LaunchAgents/<label>.plist`, `.github/workflows/task-<name>.yml`)
and the cloud-task instructions. A task decides only when a skill (or, for an
agent's task, a script) runs; it never carries logic. Beyond the fields of
`tasks/example.yaml.disabled` it may carry `agent` (the agent it belongs to),
`trigger` (`type` schedule | poll | event, `event`), `exec` (`skill` default |
`script`), `script` and `env` (secret NAMES only).

## Not in scope

Editing skills (call `/manage-skill`), running a skill now (the titular or
main-assistant does that), and creating the cloud task itself unless the
session has a tool for it and the titular confirmed (otherwise `/schedule`).

## Context

- `.claude/rules/tasks.md`: task shape and runner behaviour.
- `config/assistant.yaml`: `assistant.prefix` (label), `sheets.mcp_server`
  (allowed tools), `repo.url` (cloud prompt).
- `tasks/example.yaml.disabled`: a complete definition.
- `references/render.md`: the exact `claude -p` command, every placeholder,
  the cron to launchd mapping, launchctl commands.
- Templates: `tasks/runners/launchd.plist.tmpl`,
  `tasks/runners/github-actions.yml.tmpl`,
  `tasks/runners/cloud-task.prompt.tmpl`; for `exec: script`
  `tasks/runners/github-actions-script.yml.tmpl` and
  `tasks/runners/launchd-script.plist.tmpl`.
- `.claude/rules/agents.md`: when a task belongs to an agent.

## Procedure: create or update

**Called by `/manage-agent`** (inputs `agent=<name>`, the values of the plan's
`## Task` section, `enabled`, `commit=parent`): ask nothing. Write the YAML
with the new fields (`agent`, `trigger`, `exec`, `script`, `env`; the prompt
args are `agent=<name>`). With `enabled=false` write the YAML only: render
and load no runner. With `commit=parent` do not commit. Enabling later is an
update with `enabled=true`, which renders and loads as usual. Validation
below still applies.

1. **Parse the request**: target skill, cadence, runner, args. A task name is
   lowercase letters, digits and hyphens, short and describing the cadence and
   job (`daily-help-tech`). If `tasks/<name>.yaml` exists, this is an update:
   read it and change only what was asked.
2. **Validate the skill**: `.claude/skills/<skill>/SKILL.md` must exist. If
   it does not, say so and stop. Tasks never carry logic, so do not write
   the procedure into the task; ask the titular whether to create the skill
   with `/manage-skill` first, then come back. Also validate: `exec: script`
   only with `agent` set, `script` under `agents/<agent>/scripts/` and
   existing, runner not `cloud`; a cloud schedule at most hourly;
   `trigger.type: event` only with runner `github-actions` or `cloud`.
3. **Ask once for what is missing**, in a single AskUserQuestion with up to
   four questions, offering defaults:
   - runner: `launchd` (default on this Mac), `github-actions`, `cloud`, `manual`;
   - schedule: proposed cron in local time plus its plain-language reading;
   - args: empty unless the skill documents arguments;
   - permission mode: `dontAsk` (default). Allowed tools default to the list
     in `tasks/example.yaml.disabled`; add tools only if the skill's
     `metadata.requires` or procedure needs them (for example `Bash(gh *)`).
     Never `bypassPermissions`, never `Bash(*)`.
   Reject a schedule finer than every 5 minutes.
4. **Write `tasks/<name>.yaml`** with the fields of
   `tasks/example.yaml.disabled`, `enabled: true`, `cloud_task_id: null`
   unless already set, and a one-line `notes`.
5. **Render the runner** by reading the template and replacing the
   placeholders with Write (no external tooling), following
   `references/render.md`. The prompt is `/<skill> <args>`. `exec: script`
   uses the script templates and runs `python3 <script>`, no prompt.
   `trigger.type: event` on github-actions renders the `on:` block from
   `trigger.event` instead of `schedule`.
   - `launchd`: write `tasks/runners/out/<name>.plist` (gitignored), run
     `plutil -lint` on it, then copy and load it with the commands in
     `references/render.md` (`mkdir -p` the log folder, `launchctl bootout`
     then `launchctl bootstrap gui/$(id -u) ...`; `launchctl load -w` on old
     macOS). Confirm with `launchctl print`.
   - `github-actions`: convert the schedule to UTC and write
     `.github/workflows/task-<name>.yml`. Tell the titular to add the
     `ANTHROPIC_API_KEY` repository secret (or `CLAUDE_CODE_OAUTH_TOKEN`,
     made with `claude setup-token`) and that the workflow only runs after
     it is pushed to the default branch. Never read or write the secret.
   - `cloud`: fill `cloud-task.prompt.tmpl` and print it in the reply; it
     names the trigger type (schedule, GitHub event or API call). Ask the
     titular to run `/schedule` with it and paste back the id; when they do,
     store it in `cloud_task_id` (an update run). If the session has a tool
     that creates cloud scheduled tasks, create it directly once the titular
     confirmed, and store the returned id in `cloud_task_id`.
   - `manual`: nothing to render; print the command from "Run by hand".
6. **Test honestly.** There is no dry-run flag. For launchd, offer to fire
   it once now with `launchctl kickstart -k gui/$(id -u)/<label>` and read
   the log (`~/Library/Logs/ai-native-assistant/<name>.log`); for GitHub
   Actions, the `workflow_dispatch` button after pushing. A test run is a
   real run of the skill (it logs, commits, may write data), so ask before
   firing it. Otherwise tell the titular to check the log after the first
   scheduled run.
7. **Commit** the task files only: `git add tasks/<name>.yaml` (plus
   `.github/workflows/task-<name>.yml`) and
   `git commit -m "task(<name>): create|update <runner> <schedule> -> /<skill>"`.
   Task definitions are structural: with `git.structural_changes: pr`
   (default) do it on a branch `task/<name>`, push it and `gh pr create
   --fill`, then switch back; with `direct`, commit on the current branch and
   push if `git.auto_push`. In a cloud session that already has its own
   branch and PR, commit there.
8. `/close-run` with the log line (see "What to log").

## Procedure: list

Read every `tasks/*.yaml` (skip `*.disabled`) and reply with a table: name,
skill, schedule (plain language), runner, enabled, last run (latest
`trigger=task` line for that skill in `ops/log/`). For launchd tasks, add
whether `launchctl print gui/$(id -u)/<label>` finds it loaded, and flag any
mismatch (enabled but not loaded, or loaded but disabled). Listing changes
nothing; it still opens and closes the run.

## Procedure: disable

1. Set `enabled: false` in `tasks/<name>.yaml`.
2. Unload the runner: launchd `launchctl bootout` and delete the copy in
   `~/Library/LaunchAgents/` (commands in `references/render.md`);
   github-actions delete `.github/workflows/task-<name>.yml` (re-enabling
   renders it again); cloud ask the titular to pause the task in the app
   (`cloud_task_id` stays).
3. Commit `task(<name>): disable`, then `/close-run`.

Re-enabling is an update with `enabled: true` (render and load again).

## Procedure: remove

Confirm with the titular first (name, runner, what will be unloaded). Then
do everything in "disable", delete `tasks/<name>.yaml` and
`tasks/runners/out/<name>.plist` (git history keeps the definition), for
cloud ask the titular to delete it in the app, commit
`task(<name>): remove`, `/close-run`.

## Run by hand

From the repository directory:
`claude -p "/<skill> <args>" --permission-mode dontAsk --permission-prompts none --allowedTools "<list>" --output-format text`,
or simply type `/<skill> <args>` in a chat session.

## Data rules

The task YAML holds no secrets, tokens or personal data. API keys live only
in the GitHub repository secrets or the local keychain; never write them into
a task file, a workflow or the log. Rendered plists stay out of git.

## What to log

`skill=manage-task`, `trigger=chat`, summary like
`create daily-help-tech (launchd, 0 9 * * 1-5) -> /exec-it-support-solve-help-tech-questions`
followed by JSON `{"task":"<name>","action":"create|update|disable|remove|list","runner":"<runner>","loaded":true|false,"agent":"<name>|null","exec":"skill|script"}`.
