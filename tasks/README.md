# Recurring tasks

A task runs one skill on a schedule, unattended. It is a thin wrapper: the
skill decides what to do, the task only decides when. The full rules are in
`.claude/rules/tasks.md`; this file is the practical guide.

## How tasks work

- One file per task: `tasks/<name>.yaml` (shape in `example.yaml.disabled`).
- The prompt is always the skill invocation and nothing else:
  `/<skill> <args>`.
- Because the prompt starts with `/<skill>`, the UserPromptSubmit hook marks
  that skill as running, so `main-assistant` is skipped and the guard lets the
  skill work. The skill still runs `/open-run` and `/close-run`, writes one
  log line with `trigger=task`, and commits once at `close-run`.
- Nobody is there to approve anything. Irreversible or external actions are
  parked in the inbox with `status=manual` and a ready-to-paste prompt.
- Headless runs usually have no Google Sheets connector. They write to the
  `ops/` mirror and `ops/pending/` with `pending_sync=true`; the next chat
  `open-run` or `/sync-mirror` flushes them to the Sheet.

## Adding, changing or stopping a task

Ask the assistant ("run the help-tech sweep every weekday at 9") or call
`/manage-task` directly. It is the only skill allowed to write under `tasks/`
and `.github/workflows/task-*.yml`. It:

1. checks that `.claude/skills/<skill>/SKILL.md` exists (if not, it offers
   `/manage-skill` first: tasks never carry logic);
2. asks once for anything missing (runner, schedule, args, permission mode);
3. writes `tasks/<name>.yaml`, renders and loads the runner;
4. commits `task(<name>): ...` and logs the run.

`/manage-task` also lists tasks, disables them (`enabled: false` plus
unloading the runner) and removes them.

## Tasks that belong to an agent

An agent (`agents/<name>/`, `.claude/rules/agents.md`) owns its task: the task
is the agent's "when". `/manage-agent` calls `/manage-task` for it, so you do
not write these by hand. Extra fields, all optional:

- `agent: <name>`: the agent the task belongs to. Its prompt is
  `/<skill> agent=<name>`.
- `trigger.type`: `schedule` (default), `poll` (a schedule plus a check for
  new work) or `event`; `trigger.event` names the event (a workflow event on
  `github-actions`; `pull_request`, `release`, `issue` or `api` on `cloud`).
- `exec: script` with `script: agents/<name>/scripts/run.py` and `env`: the
  runner runs `python3 <script>` with no model. `env` lists secret names only.
  Not available on `cloud` (a cloud run always starts a Claude session).
- A new agent's task is written with `enabled: false`. Turning the agent on
  renders and loads the runner.

## Runners

| Runner | Template | Rendered to | Loaded by |
|---|---|---|---|
| `launchd` | `runners/launchd.plist.tmpl` | `runners/out/<name>.plist` (gitignored), copied to `~/Library/LaunchAgents/com.ai-native-assistant.<prefix>.<name>.plist` | `launchctl bootstrap gui/$(id -u) <plist>` |
| `github-actions` | `runners/github-actions.yml.tmpl` | `.github/workflows/task-<name>.yml` | GitHub, once pushed to the default branch; needs the `ANTHROPIC_API_KEY` (or `CLAUDE_CODE_OAUTH_TOKEN`) secret |
| `cloud` | `runners/cloud-task.prompt.tmpl` | printed text | the titular, with `/schedule` in the Claude app; the returned id goes into `cloud_task_id` |
| `manual` | none | nothing | the titular runs the command below |

Script tasks (`exec: script`) use `runners/github-actions-script.yml.tmpl`
and `runners/launchd-script.plist.tmpl` instead.

Rendering is plain placeholder substitution. The placeholders, the cron to
launchd mapping and the exact command are in
`.claude/skills/manage-task/references/render.md`. Every runner executes:

```bash
claude -p "/<skill> <args>" --permission-mode dontAsk --permission-prompts none \
  --allowedTools "Skill,Read,Glob,Grep,Write,Edit,Bash(git *),mcp__<server>__*" \
  --output-format text
```

Never add `--bare`: it skips hooks and CLAUDE.md, so the run protocol breaks.

Schedules are cron in local time. launchd uses local time directly;
GitHub Actions runs in UTC, so `/manage-task` converts the expression (and
daylight-saving changes shift it by an hour until it is re-rendered).

### Choosing a runner

- `launchd`: the task needs this Mac (local files, a local browser, a
  desktop connector).
- `cloud`: the task only needs the repository and the account's connectors;
  nothing to install, schedule kept in the app.
- `github-actions`: same as cloud but fully in the repo, with an API key
  secret.
- `manual`: run by hand when needed.

Different tasks can use different runners. In cloud and Actions runs the
`ops:` commit is pushed to `git.ops_branch` by `close-run`, so the log
survives the run.

## Running a task by hand

From the repository directory, either type `/<skill> <args>` in a chat
session, or run the same command the runner uses:

```bash
cd /path/to/this/repo
claude -p "/<skill> <args>" --permission-mode dontAsk --permission-prompts none \
  --allowedTools "Skill,Read,Glob,Grep,Write,Edit,Bash(git *)" --output-format text
```

To fire a loaded launchd task now, in its real environment:

```bash
launchctl kickstart -k "gui/$(id -u)/com.ai-native-assistant.<prefix>.<name>"
tail -f ~/Library/Logs/ai-native-assistant/<name>.log
```

There is no dry-run mode: a manual run is a real run (it logs and commits).

## Troubleshooting

**`claude: command not found` in the log.** launchd starts with a minimal
environment. The plist calls `claude` by absolute path and sets `PATH` to
`/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin`.
If `claude` moved (`command -v claude`), ask `/manage-task` to update the
task so it re-renders the plist.

**Nothing in the log at all.** Check that the job is loaded:
`launchctl print gui/$(id -u)/<label>`. Look for `last exit code`. Make sure
`~/Library/Logs/ai-native-assistant/` exists. A Mac that was off at the
scheduled time skips the run; one that was asleep runs it on wake.

**The run stops at a permission prompt or says a tool was denied.** Unattended
runs use `--permission-prompts none`, so anything outside `allowed_tools` is
denied, not asked. Add the missing tool to the task (via `/manage-task`), as
narrowly as possible (`Bash(gh issue *)`, not `Bash(*)`). A denial on a
write under `tasks/` or `.claude/skills/` comes from the guard and is
correct: a task never changes skills or tasks.

**The guard denies every tool.** The prompt must start with `/<skill>` and
the skill folder must exist in this repository. Check the rendered prompt.

**Connector absent.** Expected in headless runs. Rows land in `ops/` and
`ops/pending/` with `pending_sync=true`; open a chat session (its `open-run`
flushes them) or run `/sync-mirror`. If pending files pile up, check that
`sheets.mcp_server` in `config/assistant.yaml` matches the connector.

**TMPDIR unset.** launchd may not set it; the hooks fall back to the system
temp folder, so the guard still works.

**Authentication errors.** launchd runs use your logged-in Claude Code
credentials from the keychain (log in once with `claude` interactively).
GitHub Actions needs the `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN`
repository secret.
