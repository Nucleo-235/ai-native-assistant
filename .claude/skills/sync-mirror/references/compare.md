# Comparing Sheet tabs with the ops/ mirror

Read each tab with `get_values` (full range, skip the header row) and load the
mirror. Normalise before comparing: trim cells, booleans to `true`/`false`,
empty cells to `""`.

## log (`log!A:K` vs `ops/log/*.jsonl`)

- Key: `task_id`.
- Sheet only: append the row as a JSON line to `ops/log/<YYYY-MM of ts>.jsonl`
  with `pending_sync: false`. Report `log appended to mirror: <task_id>`.
- Mirror only, `pending_sync: true`, no pending file: report
  `log pending without file: <task_id>` (do not push it).
- Mirror only, `pending_sync: false`: report `log missing in Sheet: <task_id>`.
- Both, cells differ: report `log differs: <task_id> (<columns>)`.
- Same task_id twice in the Sheet: report `log duplicate in Sheet: <task_id>`.

## decisions (`decisions!A:E` vs `ops/decisions.md`)

- Decisions have no task_id or ts. Key: `date` + `skill` + `decision`.
- Parse mirror lines `- <date> · <skill> · <status> · <decision> · <rationale_link>`.
- Sheet only: append the mirror line (keep newest last by date). Report it.
- Mirror only: report `decision missing in Sheet: <date> <skill>`.
- Same key, different status or link: report `decision differs: ...`.

## inbox (`inbox!A:F` vs `ops/inbox.jsonl`)

- Key: `ts` + `request` (inbox has no task_id).
- Sheet only: append the JSON line to `ops/inbox.jsonl`. Report it.
- Mirror only: report `inbox missing in Sheet: <ts>` unless a pending file
  for it exists.
- Same key, different `status` or `result_link`: report
  `inbox differs: <ts> status sheet=<a> mirror=<b>` (the dashboard and
  process-inbox change status in the Sheet; do not overwrite either side).

## Output

A list of `<tab>: <kind>: <key>` lines, counted per tab, passed to close-run's
summary (`{"div":<n>,"appended":<m>}`) and to the report.
