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
- Mirror only, `trigger` other than `task`: expected (chat and inbox lines
  are repo-only by design); not a divergence.
- Mirror only, `trigger: task`, `pending_sync: false`: report `log missing in Sheet: <task_id>`.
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
- Same key, different `status` or `result_link`, and no pending file for
  that row: the Sheet wins (the dashboard and process-inbox change status
  there). Rewrite the mirror line with the Sheet's `status` and
  `result_link` and report `inbox status pulled: <ts> <mirror> -> <sheet>`.
  With a pending file, report `inbox differs: <ts> status sheet=<a> mirror=<b>`
  and change nothing.

## deliverables (`deliverables!A:L` vs `ops/deliverables.jsonl`)

- Tab missing in the Sheet: add it (`update_spreadsheet` addSheet, title
  `deliverables`, then the header row from `templates/central-sheet.md`) and
  report `deliverables tab created`.
- Key: `deliverable_id`.
- Sheet only: append the JSON line to `ops/deliverables.jsonl`. Report it.
- Mirror only with `confidential: true`: expected (mirror-only by design);
  not a divergence.
- Mirror only with `status: proposed`: expected (only confirmed deliverables
  reach the Sheet); not a divergence.
- Mirror only, confirmed or obsolete, not confidential, no pending file:
  report `deliverable missing in Sheet: <id>`.
- In the Sheet while the mirror says `confidential: true`: report
  `confidential deliverable in Sheet: <id>` (remove the Sheet row by hand).
- Both, cells differ: report `deliverable differs: <id> (<columns>)`.

## Output

A list of `<tab>: <kind>: <key>` lines, counted per tab, passed to close-run's
summary (`{"div":<n>,"appended":<m>}`) and to the report.
