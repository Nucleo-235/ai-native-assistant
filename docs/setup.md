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

## Headless runs

For launchd or CI, `claude -p` must find the skills (never pass `--bare`) and
needs a permission mode or an allow-list (`tasks/README.md`). The Sheets
connector is usually absent there; runs write to `ops/` and `ops/pending/`,
and the next chat `open-run` or `/sync-mirror` flushes them to the Sheet.
