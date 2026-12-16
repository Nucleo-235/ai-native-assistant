# Sheet I/O: shared mechanics for open-run, close-run, record-decision, sync-mirror

All Sheet access goes through the Google Sheets connector named in
`config/assistant.yaml` (`sheets.mcp_server`, written `<srv>` below) on the
spreadsheet `sheets.spreadsheet_id` (written `<sid>`). Rules: `.claude/rules/data.md`.

## Tab ranges (fixed column order)

| Tab | Range | Columns (A..) |
|---|---|---|
| `log` | `log!A:K` | ts, assistant, skill, task_id, trigger, model, effort, status, summary, link, pending_sync |
| `decisions` | `decisions!A:E` | date, skill, decision, rationale_link, status |
| `inbox` | `inbox!A:F` | ts, source, request, target_skill, status, result_link |
| `system` | `system!A:B` | key, value |
| `skills` | `skills!A:J` | name, kind, role, function, model, effort, storage, dashboard, last_run, status |
| `agents` | `agents!A:L` | name, skill, mode, trigger, runner, status, plan, last_run, runs_30d, ok_30d, review_open, flag |
| `deliverables` | `deliverables!A:L` | deliverable_id, title, kind, skill, role, link, status, version, updated, related, last_task_id, confidential |

`skills` and `agents` are generated: only `sync-mirror` writes them (clear and
rewrite, never append).

A row is always written as an array in exactly this column order. Empty
values are `""`, never omitted. Booleans are `true`/`false` (JSON) and
`TRUE`/`FALSE` in the Sheet.

## Calls

- Append: `<srv>__append_values {spreadsheetId: <sid>, range: "<tab>!A:<last>", values: [[...row]]}`
- Read: `<srv>__get_values {spreadsheetId: <sid>, range: "<tab>!A:<last>"}` (row 1 is the header; Sheet row number = array index + 1)
- Update one row: `<srv>__update_values {spreadsheetId: <sid>, range: "<tab>!A<n>:<last><n>", values: [[...row]]}`
- Clear: `<srv>__batch_clear_values {spreadsheetId: <sid>, ranges: ["<tab>!A2:<last>"]}`

## Upsert by task_id (log)

1. `get_values` on `log!D:D`. Find the first index `i` whose value equals the task_id.
2. Found: `update_values` on `log!A<i+1>:K<i+1>`. Not found: `append_values` on `log!A:K`.

## Upsert by deliverable_id (deliverables)

1. Merge first: take the existing line with this `deliverable_id` from
   `ops/deliverables.jsonl` (or, if the mirror lacks it, the Sheet row).
   Fields given now win; fields not given keep the old value. `version` not
   given: old + 1 when the deliverable itself changed (new link, republish,
   rewrite), old when only `status` or `related` changed, 1 for a new row.
2. `confidential: true`: skip the Sheet (mirror only). If that id already
   has a Sheet row (it was public before), leave it and report
   `remove deliverable <id> from the Sheet` under `Needs you`.
3. Otherwise `get_values` on `deliverables!A:A`; first index `i` equal to the
   id. Found: `update_values` on `deliverables!A<i+1>:L<i+1>`. Not found:
   `append_values` on `deliverables!A:L`.
4. Mirror: replace the line with that id in `ops/deliverables.jsonl`, else
   append (create the file if missing).

## Retry and failure

One retry per failed call, never more. A call fails when it errors, times
out, or the tool does not exist in the session. After the second failure,
treat the connector as absent for the rest of the run (switch to mirror-only).

## Pending file

On failure or absence, write `ops/pending/<task_id>.<tab>.json`. If that file
already exists (for example two decisions in one run), add a counter:
`<task_id>.<tab>.2.json`, `.3.json`, ...

```json
{
  "tab": "log",
  "op": "upsert",
  "key": {"task_id": "acme-it-support-20261204-1706-reset-vpn"},
  "row": {"ts": "2026-12-04T17:06:00Z", "assistant": "Ada", "skill": "acme-it-support",
          "task_id": "acme-it-support-20261204-1706-reset-vpn", "trigger": "chat",
          "model": "sonnet", "effort": "medium", "status": "ok",
          "summary": "Reset VPN profile for the finance laptop.", "link": "",
          "pending_sync": true},
  "created": "2026-12-04T17:06:00Z"
}
```

`op` values:
- `upsert` (log): match `key.task_id` as above.
- `upsert` (deliverables): `key` is `{"deliverable_id"}`; match it as in
  § Upsert by deliverable_id (step 3; the merge is already in `row`).
- `append` (decisions, inbox): append the row.
- `update` (decisions revocation): `key` is `{"date","skill","decision"}`; find the
  row with those three cells equal and rewrite it with `row`.

## Flush (used by open-run and sync-mirror)

For each file in `ops/pending/*.json`, oldest `created` first:
1. If `tab` is `log`, set `row.pending_sync` to `false` before writing.
2. Apply `op` to `tab` (one retry). On failure stop flushing; leave this and the
   remaining files in place and report the count left.
3. On success delete the file. If `tab` is `log`, rewrite the matching line of
   `ops/log/<YYYY-MM of row.ts>.jsonl` (same task_id) with `"pending_sync": false`.
   `decisions`, `inbox` and `deliverables` mirrors have no pending_sync field;
   deleting the file is the whole state change.

## Mirror files

| Tab | Mirror | Write rule |
|---|---|---|
| log | `ops/log/YYYY-MM.jsonl` (month of `ts`) | one JSON object per line, the 11 keys in column order; same task_id replaces the line |
| decisions | `ops/decisions.md` | `- YYYY-MM-DD · <skill> · <status> · <decision> · <rationale_link>`, newest last; remove the line `No decisions yet.` on first write |
| inbox | `ops/inbox.jsonl` | one JSON object per line, the 6 keys in column order |
| system | `ops/system.yaml` | flat `key: value` map |
| skills | `ops/skills.yaml` | `skills:` list of objects with the 10 keys |
| agents | `ops/agents.yaml` | written by `project.py` (`sync-mirror`), not by close-run |
| deliverables | `ops/deliverables.jsonl` | one JSON object per line, the 12 keys in column order (`version` a number, `confidential` a JSON boolean); same deliverable_id replaces the line |

Write JSONL lines with a single `\n` terminator and no trailing spaces. Create
the file (and month file) if missing.
