---
name: close-run
description: >-
  Run protocol, last step. Closes every skill run of this assistant. An inner
  run (a worker, a skill called inline by another run) closes light: checks
  its data, keeps learnings and decisions that pass the bar, writes no log
  line and touches no Sheet, and hands its log fields to the owner of the
  request. The owner of the request (main-assistant in chat, a task run, a
  skill the titular invoked directly) writes one outcome log line per skill
  that did work, the key deliverables and the inbox candidates with one
  script call, flushes everything to the central Sheet in one batch, commits
  and pushes ops/. Use at the end of every run. Not for runs that stopped
  with NEEDS_INPUT or RE-DELEGATE (those do not close).
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  requires: [google-sheets]
---

# close-run

Inline protocol step. Every bookkeeping write goes through one script,
`scripts/bookkeep.py` (mirror and `ops/pending/` in one call, no hand-edited
JSONL). Only the owner of the request talks to the Sheet, once, at the end.
Shapes and column orders: `references/sheet-io.md`.

## Two kinds of close

| | Inner run (`top_level=false`) | Owner of the request (`top_level=true`) |
|---|---|---|
| Who | a worker; a skill another run called inline | main-assistant in chat; a task run; a skill the titular invoked directly; `/process-inbox` |
| Log line | none: returns `log:` fields to its caller | one per skill that did work in the request |
| Sheet | never | one batched flush at the end, of what the queue holds: inbox, decisions, confirmed deliverables, task/agent log lines |
| Learnings, decisions | yes, through `bookkeep.py` (mirror + pending) | yes, same way |
| Deliverables, inbox candidates | returned to the caller | written |
| Commit | checkpoint only (`ops: wip ...`, non-ops branch) | `ops:` commit and push |

main-assistant under `/process-inbox` is in between: it writes its `items`
(owner step 2) but skips the flush and the commit, which `/process-inbox`
does once for the whole inbox.

If `top_level` is missing: `true` when `trigger` is `task` or the prompt that
started the turn invoked this skill directly; `false` inside the worker
agent or when the prompt says `top_level=false`. Still unsure: inner.

## Inputs

| Input | Required | Notes |
|---|---|---|
| `task_id`, `trigger`, `skill`, `model`, `effort` | yes | from open-run and the skill's frontmatter |
| `status` | yes | `ok` (delivered), `partial` (part done, or waiting on the titular or someone else), `error` (nothing usable) |
| `summary` | yes | the **outcome**, in English, at most 200 chars: what changed for the titular (delivered, decided, found, blocked), not the steps taken. Good: `Stage-2 structure synthesis ready; two open conflicts on platform ownership.` Bad: `Consolidated round-2 council views into one synthesis.` Skill-specific keys go in a JSON tail (`{"items":3}`) |
| `next` | no | the next step, one short clause (`titular picks option A or B`, `WI-12 starts Monday`); empty when the work is finished |
| `you` | no | `true` when that next step is the titular's |
| `link` | no | URL or repo path of the main output |
| `role`, `data_paths` | no | for learnings and the data check |
| `learnings` | no | only what changes how this skill acts next time (§ Bar) |
| `decision` | no | for `/record-decision` (it applies its own bar) |
| `proposals` | no | procedure changes for skills |
| `deliverables` | no | `{deliverable_id, title, kind, link}` plus optional `status`, `version`, `related`, `confidential`, `skill`, `role`, `last_task_id` (`.claude/rules/data.md` § Deliverables rows) |
| `items` | owner only | the log lines of the request: one per skill that did work (see main-assistant § 5) |
| `top_level`, `commit_subject`, `mode` | no | see above |

## Bar for learnings

A learning is kept only when it changes what the skill does next time: a
source that is wrong or moved, a rule the titular stated, a step that fails
and its fix. "Did X", "titular liked Y", or anything already in the context
file is not a learning. When in doubt, leave it out. At most two per run.

## Procedure: inner run

1. **Data check.** Each `data_paths` entry and each `repo` storage path of the
   skill's `data-schema.yaml` must exist. Missing: `status=partial`, note
   `missing data: <path>`.
2. **Learnings and decision.** Learnings that pass the bar go in one call:
   `echo '{"learnings":[{"role":"<role>","task_id":"<id>","text":"..."}]}' | python3 .claude/skills/close-run/scripts/bookkeep.py write`.
   A `decision`: run `/record-decision` (it writes through the same script;
   in a worker it never asks, § In a worker there).
3. **Checkpoint commit** (optional): when `git.checkpoint_commits` is true and
   the branch is not `git.ops_branch`, commit this run's own `ops/` and
   `data/` paths by name (`ops: wip <task_id> close`), push the current
   branch only. Any failure: skip.
4. **Return** to the caller (a worker puts it in `RESULT`):
   `log: <status> | <summary> | next=<next or ""> | you=<true|false> | link=<link>`
   plus `deliverables`, `proposals` and any `decision_pending`. Write
   nothing else.

## Procedure: owner of the request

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

## Failure rules

- Bookkeeping never blocks: a failed or denied Sheet call leaves the rows in
  `ops/pending/`; a failed commit or push stays local and goes to
  `Needs you`. Never ask the titular about these.
- One retry per connector call.
- No personal data, credentials or document contents in summary, learnings
  or proposals: links only.
