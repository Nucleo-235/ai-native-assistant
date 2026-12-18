---
name: process-inbox
description: >-
  Works through the assistant's inbox: every row with status open (from the
  dashboard form, a task, or a chat "add to inbox") is routed to the right
  skill through main-assistant and marked done, or parked as manual with a
  ready prompt when it needs an approval nobody can give. Use when the titular
  says "process the inbox", "what is in the queue", "handle pending requests",
  "processa a inbox", or when a recurring task runs /process-inbox. Not for
  adding items or answering a single request directly.
metadata:
  kind: system
  requires: [google-sheets]
---

# process-inbox

Runs inline, in chat or as a task (`Execute /process-inbox`). It routes; it
never does an item's work itself.

## Procedure

1. `task_id = process-inbox-<YYYYMMDD>-<HHMM>-run`; `/open-run` with
   `trigger=chat` (titular asked) or `trigger=task` (prompt was
   `Execute /process-inbox`). Note `attended = (trigger == chat)`.
2. Read the inbox: Sheets connector `get_values` on `inbox!A:F` of
   `sheets.spreadsheet_id`; if the connector is absent or fails, read
   `ops/inbox.jsonl` (last line per `ts` wins). Keep rows with
   `status=open`, oldest first. None: go to step 5 with "inbox empty".
3. For each row (one at a time, in order):
   1. Set `status=in_progress` (Sheet row via `update_values`, plus a mirror
      line in `ops/inbox.jsonl`; on Sheet failure, mirror with
      `pending_sync=true` and `ops/pending/<task_id>.inbox.json`).
   2. Invoke `/main-assistant` with the row's `request` verbatim, plus
      `trigger=inbox`, `inbox_ts=<row ts>`, `target_skill=<row target_skill>`
      as a hint, and `attended=<true|false>`. main-assistant opens its own
      run, triages, delegates and closes without committing.
   3. From its report:
      - all items done: `status=done`, `result_link` = link from `Recorded:`
        (or the orchestrator `task_id` when there is no link);
      - needs an approval or answer and `attended`: main-assistant already
        asked the titular; treat as above;
      - needs an approval or answer and not `attended` (a `NEEDS_INPUT`, or
        `pending_approvals` returned by main-assistant): `status=manual`,
        `result_link` = the ready prompt below (for a pending approval, its
        `prompt` with the `prepared_at` link); the rest of the row's work is
        already done;
      - error: leave `status=open`, note the row in the summary.
   4. Write the new status the same way as 3.1.
4. Ready prompt for `manual` rows (one line, pasteable in chat):
   `/main-assistant <original request> -- pending: <question or action>. Approved by titular: <fill>. (run <orchestrator task_id>)`
   The trailing run id links the row to its log line and session on the
   dashboard (`.claude/rules/data.md` § Inbox rows).
5. `/close-run` with `status` (`ok`, `partial` if any row is manual or
   errored), summary
   `Processed <n> inbox rows: <d> done, <m> waiting for you. {"done":[...ts],"manual":[...ts],"errors":[...ts]}`.
   Each main-assistant call already wrote its skills' log lines to the
   mirror. This run is the owner: `/close-run` (`top_level=true`) flushes
   every pending row in one batch and commits `ops/` and `data/` once
   (`ops: process-inbox <task_id>`) when `git.auto_commit` is true.
6. Report in three lines in `language`: `Done:` / `Recorded:` / `Needs you:`
   (list `manual` rows with their prompts).

## Rules

- Never delete inbox rows; only change `status` and `result_link`.
- Rows with `status=candidate` are proposals (e.g. from `/manage-skill` in an
  unattended run): list them under `Needs you:`; do not process them.
- Max 10 rows per run; the rest wait for the next run (say how many).
