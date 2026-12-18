---
name: open-run
description: >-
  Run protocol, step 1. Opens every skill run of this assistant: validates
  config/assistant.yaml, loads ops/system.yaml and the core and role
  contexts and reads the calling skill's data-schema.yaml. Never touches the
  Sheet: the owner of the request flushes once, at close-run. Use as the first step of every
  role, function and system skill run, inside workers and task runs alike.
  Does not log anything and does not close the run (that is /close-run).
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  requires: []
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
| `top_level` | no | `false` inside a worker or an inline callee; else `true` |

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
   If `ops/contexts/archive/<role>.md` exists (older learnings rolled out of
   the role context), never read it whole: `grep -i -m 20` it for two to four
   keywords of the request and keep only the matching lines.
5. **Data schema.** If `.claude/skills/<skill>/data-schema.yaml` exists, read it
   and keep the entities, fields and storage: the skill writes exactly that shape.
   Fields with `sensitive: true` are link-only.
6. **Pending.** Count `ops/pending/*.json` (`ls`, no read). Nothing else:
   no connector probe, no flush. The owner's close-run (and `/sync-mirror`)
   flushes everything in one batch; an inner run never touches the Sheet.
7. **Inner run** (`top_level=false`): skip steps 3 and 6; keep `core.md`,
   the role context and the data schema (a worker does not share its
   caller's context).
8. **Print the opening state** (exactly this block, values filled):

```
OPENING STATE
task_id: <task_id>
trigger: <trigger>
skill: <skill>
contexts: core.md (updated <date|none>), <role>.md (updated <date|none|missing>)
data_schema: <entity names | none>
pending: <n> waiting for the owner's flush
```

The calling skill carries `task_id`, `trigger` and `top_level` to `/close-run`.

## Failure rules

- Missing config values stop the run (no log line: nothing ran).
- Any other missing file is reported in the block, not fatal.
