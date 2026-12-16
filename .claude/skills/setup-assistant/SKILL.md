---
name: setup-assistant
description: >-
  First-run setup of this assistant repository: asks the display name, skill
  prefix, titular, reply language, storage default and sensitive-data
  policy; collects the titular's working context into ops/contexts; fills
  config/assistant.yaml; creates the central Google Sheet from the template
  (or adopts an existing one); publishes the dashboard artifact; writes the
  system tab and ops/system.yaml; writes the first log line; commits. Use when
  config/assistant.yaml still has <fill> values, when the titular says "set up
  the assistant", "configure", "bootstrap", "start from the template", or when
  open-run reports the configuration is incomplete. Also re-runnable to change
  a parameter (prefix, language, sheet id).
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  tier: deep
  requires: [google-sheets, google-drive, claude-artifacts]
---

Runs inline (it asks questions). It is the only skill that may edit
`config/assistant.yaml` and the `system` tab wholesale.

## 1. Collect parameters

Read `config/assistant.yaml`. Ask, in one `AskUserQuestion` call, only what
is still `<fill>` or what the titular asked to change:

| Parameter | Question | Validation |
|---|---|---|
| `assistant.display_name` | What should the assistant be called? | non-empty |
| `assistant.prefix` | Skill prefix (e.g. `exec`)? | `^[a-z][a-z0-9]{1,11}$`, no hyphen |
| `assistant.titular` | Who does it serve (name, function, company)? | non-empty |
| `assistant.language` | Reply language (`en`, `pt-BR`, ...)? | BCP-47-like |
| `storage.default` | Default place for skill data: repo / sheet / drive / none? | one of those |
| `data.sensitive_policy` | May personal data and confidential working context live in this repository? `link-only` (no, default) / `private-repo` (yes, only I can read it) | ask on first setup; `private-repo` only if `gh repo view --json visibility` says `PRIVATE` and the titular confirms who can read it |
| `sheets.spreadsheet_id` | Create a new central Sheet, or paste an existing id? | see step 2 |
| `sheets.connector_name` | How is the Google Sheets connector named in Settings > Connectors? | default `Google Sheets` |
| `dashboard.title` | What should the dashboard be called? It is named for who reads it (the titular or their area), not for the assistant | default `<titular's function> Dashboard` (e.g. `CTO Dashboard`); `""` falls back to `<display_name> — Dashboard` |

Also detect `sheets.mcp_server`: find a tool whose name ends in
`__append_values` and starts with `mcp__`; the prefix before `__append_values`
is the server name. If none exists, say so and continue with
`sheets.mcp_server` empty (mirror-only mode).

## 2. Central Sheet

If the titular chose "create":

1. Create a spreadsheet named `<display_name> Central` with the Google Drive
   connector (`create_file` with mime type
   `application/vnd.google-apps.spreadsheet`), or with the Sheets connector if
   it offers creation.
2. With the Sheets connector `update_spreadsheet` (batchUpdate): rename the
   default sheet to `log`; add sheets `decisions`, `inbox`, `system`, `skills`, `agents`, `deliverables`;
   freeze row 1 on each.
3. Write the header rows from `templates/central-sheet.md` with
   `update_values` on `<tab>!A1` (`skills` and `agents` are generated: header
   row only, `sync-mirror` fills them).

If the titular pasted an id: `get_spreadsheet` to list its tabs; add missing
tabs and headers; never delete or reorder existing ones. If any tab has
different headers, stop and show the difference; do not overwrite.

Store the id in `config/assistant.yaml`.

## 3. Dashboard

Follow `dashboard/README.md`: substitute `{{display_name}}`, `{{prefix}}`,
`{{spreadsheet_id}}`, `{{data_source}}`, `{{sheets_connector_name}}`,
`{{dashboard_title}}` (from `dashboard.title`; empty when unset), `{{repo_url}}` (from `git remote get-url origin`, https form) and `{{repo_branch}}` (from `git.ops_branch`) in a copy
of `dashboard/index.html`,
publish it with the artifacts connector (`publish_version`, title
`dashboard.title`, or `<display_name> — Dashboard` when it is empty, icon
`chart`), and store the URL in
`dashboard.artifact_url`. If the artifacts connector is absent, skip and say
how to publish later (the README has the steps).

## 4. Write configuration

1. Rewrite `config/assistant.yaml` with the collected values; keep every
   other key as is; set `repo.url` from `git remote get-url origin` if any.
2. Write `ops/system.yaml` and the `system` tab (key/value rows):
   `assistant_name`, `prefix`, `titular`, `language`, `repo_url`,
   `dashboard_url`, `kit_version`, `storage_default`,
   `model_policy_version` (`1`), `phase` (`1`).
3. Context: follow `references/context-intake.md`. It asks for the
   titular's working context (paste, file, link or a short interview) and
   writes `ops/contexts/core.md` (from `templates/skills/context.md`, with
   `updated: <today>` and the titular line in `## Facts`) plus
   `ops/contexts/reference/*.md` when the material is long, applying
   `data.sensitive_policy`.

## 5. First run and commit

1. `git add -A` (config, ops, dashboard changes).
2. `/close-run` with `skill=setup-assistant`, `trigger=chat`, `status=ok`,
   `top_level=true`, `commit_subject: chore(setup): configure <display_name> (<prefix>)`,
   summary `Setup completed. {"prefix":"<prefix>","sheet":"<id>"}` and the
   dashboard URL as link. This writes the first log line to the Sheet and to
   `ops/log/` and makes the commit.

## 6. Acceptance checks (report each as pass/fail)

1. `config/assistant.yaml` has no `<fill>` left.
2. `get_values` on `log!A1:K2` returns the header and the first row.
3. `ops/log/<YYYY-MM>.jsonl` has that row with `pending_sync=false`
   (or `true` with a file in `ops/pending/` if the connector was absent).
4. The dashboard URL opens (if published).
5. The guard works: tell the titular to start a new session and type
   `list files`; the first tool call must be denied until `/main-assistant`
   runs. (Cannot be tested from inside this run.)

End with the three lines `Done:` / `Recorded:` / `Needs you:` in the chosen
language, listing anything skipped (connector absent, dashboard not published).

## Re-running

`/setup-assistant context` re-runs only step 4.3 (and the policy question
if the titular asks to change it); it rewrites `core.md` and the reference
files, keeps `## Learnings`, and commits `chore(setup): context`.

Changing `prefix` after skills exist is a rename of every
`.claude/skills/<old>-*` folder and its frontmatter: refuse unless the titular
confirms, then do it with `git mv`, update `metadata.prefix`, regenerate the
projection with `/sync-mirror`, and commit `chore(setup): prefix <old> -> <new>`.
