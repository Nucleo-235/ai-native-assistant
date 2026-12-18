# close-run: owner of the request

Read this file only when this close is the owner's (main-assistant in chat, a task run, a skill the titular invoked directly). Inner runs (workers) never need it.

## Procedure

1. **Data check**, as in the inner run, for its own work.
2. **One write.** Build one batch and run
   `python3 .claude/skills/close-run/scripts/bookkeep.py write < batch.json`
   (or `echo '<json>' |`). The batch holds:
   - `log`: one entry per item, `{skill, task_id, trigger, model, effort, status, summary, link, next, you, request}`.
     `request` is the owner's `task_id` when the owner is main-assistant or
     process-inbox; leave it out otherwise. The script adds `ts`,
     `assistant`, `session`, `pending_sync` and builds the summary tail; a
     second write with the same `task_id` replaces the line. Chat and inbox
     lines stay in `ops/log/` only; `trigger=task` lines are queued for the
     Sheet.
   - `deliverables`: every key deliverable of the request (workers' lines
     minus skipped `?` lines); the script merges with the mirror, bumps
     `version` when link, title or kind changed, and queues for the Sheet
     only rows with status `confirmed` or `obsolete` that are not
     confidential. When the titular confirms a deliverable, pass it again
     with `status: confirmed`.
   - `inbox`: one row per proposal, `{"source":"<trigger; inbox->chat>","request":"<skill>: <proposal>","target_skill":"manage-skill","status":"candidate","result_link":"<task_id>"}`.
   - `learnings`: the owner's own, if any.
   The script prints the files it wrote and `warnings` (summary too long,
   bad id): fix and rerun the entry, never hand-edit the mirror.
3. **Flush** (skip when `ops/pending/` is empty, which is the usual case for
   a chat request with no inbox row, decision or confirmation; otherwise only
   when the Google Sheets connector is available: load
   `<srv>__get_values,<srv>__append_values,<srv>__update_values` with
   ToolSearch; none returned = skip to step 4, the rows wait in
   `ops/pending/`). Run `python3 .claude/skills/close-run/scripts/bookkeep.py plan`.
   For each tab in its output:
   - `append` not empty: ONE `append_values` on `range` with all its rows.
   - `updates` not empty: ONE `get_values` on `lookup`; for each update,
     find the row whose key cells equal `key` (row number = index + 1) and
     `update_values` that row; not found: append it when `if_missing` is
     `append`, else skip.
   - Then `python3 .claude/skills/close-run/scripts/bookkeep.py done <the tab's append_files and update files>`.
   A failed call: one retry, then stop flushing; the remaining files stay
   for the next owner close or `/sync-mirror`. Never ask about it.
4. **Commit and push**, when `git.auto_commit` is true:
   `git add ops data <data_paths>`,
   `git commit -m "<commit_subject or ops: <skill> <task_id>>"` (attribution
   lines the session requires at the end). Nothing staged: skip. Then, when
   `git.auto_push` is true:
   `python3 .claude/skills/close-run/scripts/push_ops.py --ops-branch <ops_branch>`.
   It fast-forwards the ops branch, or replays the ops commits onto it in a
   temporary worktree (append-only mirror files merged line by line), merges
   it back into the current branch, never forces. `ops_push`
   `pushed`/`already` is done; `conflict`, `failed` or `skipped` leaves the
   commit local: say so in `Needs you` with the `detail`.
5. **Report**, three lines in `assistant.language` (labels in English):

```
Done: <what was done, one line>
Recorded: <n> log line(s) -> <Sheet|mirror, pending n>; <decisions; inbox candidates; deliverable ids>
Needs you: <what depends on the titular, or "nothing">
```

