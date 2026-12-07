# Setup

`/setup-assistant` does everything below in one run. This page is the manual
version, for when a connector is missing or you want to see what changes.

## 1. Parameters

Edit `config/assistant.yaml`:

```yaml
assistant:
  display_name: "Ada"
  skill: main-assistant
  prefix: "exec"
  titular: "Jane Doe, Head of Operations, Example Co"
  language: pt-BR
sheets:
  spreadsheet_id: "<the id in the Sheet URL>"
  mcp_server: "mcp__<server-id>"   # prefix of the connector's tools, see /mcp
storage:
  default: repo
```

The hooks read `display_name`, `skill`, `prefix`, `language` and
`spreadsheet_id` from this file at every session start.

## 2. Central Sheet

Create a Google Spreadsheet with the tabs and headers in
`templates/central-sheet.md` (five tabs, row 1 frozen). Paste its id into
`sheets.spreadsheet_id`. Nothing else in the Sheet is required.

## 3. Dashboard

See `dashboard/README.md`. In short: substitute the four placeholders in
`dashboard/index.html`, publish it as a Claude artifact, and paste the URL into
`dashboard.artifact_url`.

## 4. System tab and mirror

Write these keys to the `system` tab and to `ops/system.yaml`:
`assistant_name`, `prefix`, `titular`, `language`, `repo_url`,
`dashboard_url`, `kit_version`, `storage_default`, `model_policy_version`,
`phase`.

## 5. First commit

```bash
git add -A && git commit -m "chore(setup): configure <display_name> (<prefix>)"
```

## 6. Check

Start a new Claude Code session in the folder and type `list files`. The
first tool call must be denied by the guard. Type `/main-assistant list
files`: it runs, delegates nothing (a pure question), and answers.

## Renaming the entry skill

Optional. `git mv .claude/skills/main-assistant .claude/skills/<new>`, set
`assistant.skill: <new>` in `config/assistant.yaml`, and update the mentions
in `CLAUDE.md`, `.claude/rules/routing.md`, `README.md` and
`docs/protocol.md`. The hooks and the worker agent use the config value.

## Cloud sessions and cloud tasks

A Claude Code session in the cloud, or a cloud scheduled task, clones the
repository: skills, rules and hooks load from it, and there is no trust
dialog. Three things matter:

1. **Push policy.** The session's commits live on its own branch until
   pushed. `close-run` pushes `ops:` commits straight to `git.ops_branch`
   (`main` by default) when `git.auto_push` is true, so a task run keeps its
   log line even though the session is discarded. This holds even when the
   session's branch carries structural work: `close-run` replays the ops
   commits onto `git.ops_branch` (`scripts/push_ops.py`), so no ops history
   is stranded on a PR branch. Structural changes go
   through a pull request (`git.structural_changes: pr`). Keep
   `auto_push: true` for any installation that runs in the cloud.
2. **Connectors.** The account's connectors (Google Sheets, Drive, the
   artifacts connector) are available in cloud sessions and cloud tasks, so
   those runs write to the Sheet directly (`open-run` reports `online`).
   Mirror-first mode only applies to local headless runs (launchd, CI)
   where no connector is configured.
3. **Runner.** `launchd` is for this Mac only. Cloud tasks use
   `runner: cloud` (the definition stays in `tasks/<name>.yaml`, the schedule
   lives in the app) or `runner: github-actions` (everything in the repo).
   Each task picks its own runner.

Nobody can answer questions in a cloud task, so approvals become inbox
rows with `status=manual` and a ready prompt, and `manage-skill` records a
`candidate` instead of creating a skill.

## Headless runs

For launchd or CI, `claude -p` must find the skills (never pass `--bare`) and
needs a permission mode or an allow-list (`tasks/README.md`). The Sheets
connector is usually absent there; runs write to `ops/` and `ops/pending/`,
and the next chat `open-run` or `/sync-mirror` flushes them to the Sheet.
