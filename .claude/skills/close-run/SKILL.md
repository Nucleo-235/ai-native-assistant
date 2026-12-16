---
name: close-run
description: >-
  Run protocol, last step. Closes every skill run of this assistant: checks
  the skill's data was written, appends learnings to the role context,
  records a decision through /record-decision, upserts key deliverables in
  the deliverables registry, writes exactly one log line
  (Sheet first, ops/log mirror second, ops/pending fallback), turns
  procedure-change proposals into inbox candidates for manage-skill, commits
  ops/ and data/ when this is the top-level run, and returns the
  Done/Recorded/Needs you report. Use at the end of every run, including
  workers and task runs. Not for runs that stopped with NEEDS_INPUT or
  RE-DELEGATE (those do not close).
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  requires: [google-sheets]
---

# close-run

Inline protocol step. Sheet mechanics (ranges, upsert, retries, pending file,
mirror formats): `references/sheet-io.md`.

## Inputs

| Input | Required | Notes |
|---|---|---|
| `task_id` | yes | from open-run |
| `trigger` | yes | `chat` \| `task` \| `inbox` |
| `status` | yes | `ok` \| `partial` \| `error` |
| `summary` | yes | English, at most 300 chars in total, including an optional JSON tail, e.g. `Sent 3 reminders. {"items":3}`. close-run adds the `session` key itself (step 6a); it does not count toward the 300 |
| `link` | no | URL or repo path of the main output, else `""` |
| `skill`, `model`, `effort` | yes | the skill's name and its frontmatter `model`/`effort` |
| `role` | no | for learnings |
| `data_paths` | no | files the skill wrote (repo storage) |
| `learnings` | no | short English bullets |
| `decision` | no | text (+ rationale) for /record-decision |
| `proposals` | no | procedure changes for skills |
| `deliverables` | no | key deliverables to register (`.claude/rules/data.md` § Deliverables rows): list of `{deliverable_id, title, kind, link}` plus optional `status` (default `proposed`), `version`, `related`, `confidential` (default `false`), `skill`, `role`, `last_task_id` (default: this run's). Passed by main-assistant (from its workers' `deliverables:` lines), a task run or a skill invoked directly; a worker reports them in `RESULT` instead |
| `top_level` | yes | `true` only for the run that owns the turn: main-assistant's own close in chat, a task run, or a system skill the titular invoked directly. Workers and inline callees pass `false` |
| `commit_subject` | no | overrides the default subject (used by sync-mirror) |
| `mode` | no | from open-run; if absent, detect as open-run step 6 does |

## Procedure (in this order)

1. **Skill data.** The skill already wrote its data. For each `data_paths`
   entry and each `repo` storage path in its `data-schema.yaml`, check the
   file exists. Missing: set `status` to `partial` and add
   `missing data: <path>` to `Needs you`. Do not write skill data here.
2. **Deliverables.** For each `deliverables` entry, fill `skill`, `role`,
   `last_task_id` and `updated` (today, UTC) when absent, and upsert it by
   `deliverable_id` (`references/sheet-io.md` § Upsert by deliverable_id):
   Sheet `deliverables` unless `confidential` is `true`, then the line in
   `ops/deliverables.jsonl`. Sheet write failed or denied: the mirror line
   plus `ops/pending/<task_id>.deliverables[.<n>].json` (`op: upsert`).
   Count them for the report.
3. **Learnings.** If `learnings` and `role` are set, append to the
   `## Learnings` section of `ops/contexts/<role>.md`:
   `- YYYY-MM-DD (<task_id>): <learning>` (one line each), and set the
   `updated:` header to today. If the file is missing, create it with
   `updated: <today>` and the sections `## Facts`, `## Rules`,
   `## Open items`, `## Learnings`.
4. **Decision.** If `decision` is set, run `Skill(record-decision)` with the
   text, `skill`, `task_id` and rationale. Keep the line it returns. Inside a
   worker it never asks: a decision it cannot record comes back as
   `decision_pending`; add it to the worker's `pending_approvals` and go on
   (`record-decision` § In a worker).
5. **Proposals.** For each proposal write one inbox row (never edit a skill):
   `{"ts": <now>, "source": <trigger, mapped inbox->chat>, "request": "<skill>: <proposal, max 300 chars>", "target_skill": "manage-skill", "status": "candidate", "result_link": "<task_id>"}`.
   The `task_id` in `result_link` is what lets the dashboard link the item
   to this run and its session (`.claude/rules/data.md` § Inbox rows).
   Sheet `inbox!A:F` append, then mirror line in `ops/inbox.jsonl`; on
   failure write the mirror line and `ops/pending/<task_id>.inbox.json`
   (`op: append`).
6. **Log line (exactly one per task_id).**
   a. Build the row with all 11 keys: `ts` = `date -u +%Y-%m-%dT%H:%M:%SZ`,
      `assistant` = `assistant.display_name`, `pending_sync` = `false`.
      Session: run `bash .claude/skills/close-run/scripts/session-ref.sh`;
      when it prints something, add `"session":"<that>"` to the summary's
      JSON tail (create the tail `{"session":"..."}` if the summary has
      none). It is a claude.ai/code session link, or `local:<id>` for a
      local session; the dashboard shows it as "Open origin session" or a
      `claude --resume` command. A worker's close and its main-assistant's
      close carry the same session. A script that writes its own log line
      (`agents/_lib/runlog.py`) has no session and adds nothing.
   b. Mode `online`: upsert by task_id on `log` (`sheet-io.md` § Upsert, one
      retry). Success: mirror with `pending_sync: false`.
   c. Mode `mirror-only`, the write failed, or the tool call was denied
      (permission refused): set `pending_sync: true`, mirror it, and write
      `ops/pending/<task_id>.log.json` (`op: upsert`). Never ask the titular
      about it and never stop the run (`.claude/rules/autonomy.md`).
   d. Mirror = `ops/log/<YYYY-MM>.jsonl` (month of `ts`; create if missing).
      If a line with this task_id exists, replace it; otherwise append.
   Exact mirror line:

```json
{"ts":"2026-12-04T17:06:00Z","assistant":"Ada","skill":"acme-it-support-reset-vpn","task_id":"acme-it-support-reset-vpn-20261204-1706-finance-laptop","trigger":"chat","model":"sonnet","effort":"medium","status":"ok","summary":"Reset VPN profile for the finance laptop. {\"tickets\":1}","link":"https://tickets.example.com/IT-42","pending_sync":false}
```

7. **Commit (top-level run only).** Commit only when `top_level` is `true`
   and `git.auto_commit` is true. If `top_level` is missing, infer it: `true`
   when `trigger` is `task` or the prompt that started the turn invoked this
   skill directly; `false` when the prompt or delegation block contains
   `do not commit` or `top_level=false` (a worker) or when running inside the worker agent. When
   still unsure, do not commit and say so in `Needs you`.
   **Not top-level (workers, inline callees):** when `git.checkpoint_commits`
   is true and the current branch is not `git.ops_branch`, commit this run's
   own `ops/` and `data/` paths by name as a checkpoint
   (`ops: wip <task_id> close`) and push the current branch only
   (`.claude/rules/autonomy.md` § Git). Index locked or any failure: skip
   silently; the top-level close commits it. Otherwise do not commit.
   `git add ops data <data_paths>` then
   `git commit -m "<commit_subject or ops: <skill> <task_id>>"`, ending the
   message with the attribution lines required by the session, if any.
   Nothing staged: skip silently.
   **Push (only after a commit here, and only when `git.auto_push` is true).**
   Ops commits always land on `git.ops_branch`, whatever branch the run is on,
   so no session's ops history is stranded on a branch. Run once:
   `python3 .claude/skills/close-run/scripts/push_ops.py --ops-branch <ops_branch>`
   It prints one JSON line and does this:
   - Branch only carries `ops:`/`chore(setup):` commits: fast-forward push
     to the ops branch.
   - Otherwise (structural work, merge commits, or the push was rejected):
     replays the branch's ops commits that are not yet on the ops branch,
     oldest first, onto it in a temporary worktree and pushes that.
     Conflicts in the append-only mirror files (`ops/log/*.jsonl`,
     `ops/inbox.jsonl`, `ops/deliverables.jsonl`, `ops/decisions.md`) are
     merged line by line (a line with the same `task_id`, `deliverable_id`,
     or inbox `ts`+`request`, is replaced, not duplicated). Then it merges the ops branch back into the current branch
     and pushes it, so a PR in progress no longer carries those lines.
   - Never force-pushes.
   Read the result: `ops_push` `pushed`/`already` is done. `conflict` (a
   conflict outside those files, exit 3) or `failed`/`skipped`: the commit
   stays local; say so in `Needs you` with the `detail`. `branch_push`
   `merge-conflict`/`failed`: the ops branch is fine; mention it in
   `Needs you` so the PR branch is updated by hand.
8. **Report.** Return exactly three lines, in `assistant.language` for the
   titular (field labels stay in English):

```
Done: <what was done, one line>
Recorded: <task_id> -> log (<Sheet|mirror, pending_sync>)<; decision; N inbox candidates; deliverable ids; data paths>
Needs you: <what depends on the titular, or "nothing">
```

## Failure rules

- Bookkeeping never blocks: a denied or failed Sheet write uses the pending
  fallback, a denied or failed commit or push stays local and goes to
  `Needs you`. Never ask the titular for these and never stop the run.
- One retry per connector call, then mirror-only for the rest of the run.
- Summary over 300 chars: shorten the prose, keep the JSON tail valid.
- Never write a second log row for the same task_id; update it.
- No personal data, credentials or document contents in summary, learnings
  or proposals: links only.
