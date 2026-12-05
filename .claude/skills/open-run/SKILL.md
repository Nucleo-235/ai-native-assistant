---
name: open-run
description: >-
  Run protocol, step 1. Opens every skill run of this assistant: validates
  config/assistant.yaml, loads ops/system.yaml and the core and role
  contexts, reads the calling skill's data-schema.yaml, detects whether the
  Google Sheets connector is available (online vs mirror-only), flushes
  ops/pending/, and prints the opening state. Use as the first step of every
  role, function and system skill run, inside workers and task runs alike.
  Does not log anything and does not close the run (that is /close-run).
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  requires: [google-sheets]
---

# open-run

Inline protocol step. Never delegated, never commits, never writes a log line.
Sheet mechanics (ranges, retries, pending file shape, flush):
`.claude/skills/close-run/references/sheet-io.md`.

## Inputs

Read them from the invoking prompt or the worker delegation block
(`task_id:`, `trigger:`, `role:` lines).

| Input | Required | Default |
|---|---|---|
| `skill` | yes | the skill that invoked open-run |
| `task_id` | no | generated (step 1) |
| `trigger` | no | `chat` (`chat` \| `task` \| `inbox`) |
| `role` | no | `metadata.role` of the calling skill, if any |

## Procedure

1. **task_id.** If absent, generate `<skill>-<YYYYMMDD>-<HHMM>-<slug>` in UTC:
   `date -u +%Y%m%d-%H%M`; `slug` = 2 to 4 lowercase words from the request,
   hyphen-joined, `[a-z0-9-]` only, max 30 chars. Never change a task_id that was
   given (a re-delegation after `NEEDS_INPUT` reuses it).
2. **Config.** Read `config/assistant.yaml`. If any value is still `"<fill>"`,
   stop and print:
   `open-run: config/assistant.yaml is not set up (<keys still <fill>>). Run /setup-assistant first.`
   Keep `assistant.display_name`, `assistant.prefix`, `assistant.language`,
   `sheets.spreadsheet_id`, `sheets.mcp_server`, `git.*`,
   `data.sensitive_policy` (absent: `link-only`) for the run.
3. **System.** Read `ops/system.yaml` (missing: note `system: missing` and go on).
4. **Contexts.** Read `ops/contexts/core.md`. If `role` is set, read
   `ops/contexts/<role>.md` (missing: note `missing`; close-run creates it when
   it has learnings). From each file take the `updated:` header value.
   List `ops/contexts/reference/*.md` without reading them: read one only
   when the request needs it (`core.md` § References says what each holds).
5. **Data schema.** If `.claude/skills/<skill>/data-schema.yaml` exists, read it
   and keep the entities, fields and storage: the skill writes exactly that shape.
   Fields with `sensitive: true` are link-only.
6. **Mode.** Load the connector tools with ToolSearch
   `select:<mcp_server>__get_values,<mcp_server>__append_values,<mcp_server>__update_values`.
   - Tools returned: call `get_values` on `system!A1:B1` once as a probe (one
     retry). Success = mode `online`; failure = `mirror-only`.
   - Tools not returned = `mirror-only` (normal in headless task runs).
7. **Flush.** If mode is `online` and `ops/pending/` holds `*.json` files, flush
   them as described in `sheet-io.md` § Flush. Count flushed and left. If the
   connector fails during the flush, switch mode to `mirror-only` for the run.
8. **Print the opening state** (exactly this block, values filled):

```
OPENING STATE
mode: online | mirror-only
task_id: <task_id>
trigger: <trigger>
skill: <skill>
contexts: core.md (updated <date|none>), <role>.md (updated <date|none|missing>)
data_schema: <entity names | none>
pending: flushed <n>, left <m>
```

The calling skill carries `mode`, `task_id` and `trigger` to `/close-run`.

## Failure rules

- Missing config values stop the run (no log line: nothing ran).
- Any other missing file is reported in the block, not fatal.
- Never retry a connector call more than once.
