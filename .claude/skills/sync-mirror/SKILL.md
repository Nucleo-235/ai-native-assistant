---
name: sync-mirror
description: >-
  Reconciles the central Google Sheet with the repo mirror ops/: flushes
  ops/pending/, compares log, decisions, inbox and deliverables and reports divergences,
  regenerates the skills projection (ops/skills.yaml and the Sheet `skills`
  tab) from .claude/skills/<prefix>-* and the agents projection (ops/agents.yaml
  and the Sheet `agents` tab) from agents/*/agent.yaml, mirrors the system tab, flags when the
  dashboard artifact must be republished, then commits and optionally pushes.
  Use on request ("sync", "reconcile the sheet", "refresh the skills tab"),
  after manage-skill changes skills, or as a recurring task
  (`Execute /sync-mirror`). Not for editing skills or data rows by hand.
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  requires: [google-sheets]
---

# sync-mirror

Runs inline. Sheet mechanics: `.claude/skills/close-run/references/sheet-io.md`.
Comparison detail: `references/compare.md`.

## Procedure

1. **Open.** `/open-run` with skill `sync-mirror`, the given task_id/trigger
   (default `chat`; `task` when run by a task). Load the connector tools
   (`<srv>__get_values,<srv>__append_values,<srv>__update_values,<srv>__batch_clear_values`)
   with ToolSearch and probe `system!A1:B1` once. Unreachable: do step 4
   (ops/skills.yaml and ops/agents.yaml only), step 6 (mirror only) and
   steps 7 to 9, and report `Sheet not reachable: reconciliation skipped`.
2. **Flush** `ops/pending/` in one batch: `bookkeep.py plan`, the batched
   calls, `bookkeep.py done` (`.claude/skills/close-run/references/sheet-io.md`
   § Flush).
3. **Compare log, decisions, inbox, deliverables** per `references/compare.md`. Append Sheet
   rows missing from the mirror to the mirror files. Never delete or rewrite
   Sheet rows here, and never push mirror-only rows to the Sheet unless they
   have a pending file (already flushed). List everything else as divergence.
4. **Skills projection.**
   a. Read `assistant.prefix`. For each `.claude/skills/<prefix>-*/SKILL.md`,
      parse the frontmatter: `name`, `model`, `effort`, `metadata.kind`,
      `metadata.role`, `metadata.function`, `metadata.storage`,
      `metadata.dashboard`, `metadata.status` (default `active`).
   b. `storage` cell = comma-separated `<entity>:<where>` pairs, or `none`.
   c. `last_run` = max `ts` of lines in `ops/log/*.jsonl` whose `skill` equals
      the name, else `""`.
   d. Write `ops/skills.yaml`:
      ```yaml
      generated: 2026-12-04T17:06:00Z
      skills:
        - {name: acme-it-support, kind: role, role: it-support, function: "", model: sonnet, effort: medium, storage: none, dashboard: none, last_run: "2026-12-03T09:00:12Z", status: active}
      ```
      (`skills: []` when none.)
   e. Online: `batch_clear_values` `["skills!A1:J"]`, then `update_values`
      `skills!A1:J<n+1>` with the header row
      `[name, kind, role, function, model, effort, storage, dashboard, last_run, status]`
      followed by one row per skill. The `skills` tab is never appended to.
4b. **Agents projection.**
   a. Run `python3 .claude/skills/manage-agent/scripts/project.py --json`. It
      reads `agents/*/agent.yaml` and `ops/log/`, writes `ops/agents.yaml` and
      prints `{"header": [...], "rows": [[...], ...]}` (strings). No model work.
   b. Online: if `get_spreadsheet` shows no `agents` tab, add it with one
      `update_spreadsheet` add-sheet request (title `agents`). Then
      `batch_clear_values` `["agents!A1:L"]`, then `update_values`
      `agents!A1:L<n+1>` with the header and rows the script printed
      (`n` = number of rows). The `agents` tab is never appended to.
   c. Mirror-only: the script still writes `ops/agents.yaml`; skip the Sheet.
5. **System tab.** `get_values` `system!A:B` and read `ops/system.yaml`.
   - Key only in the Sheet: add it to the mirror.
   - Key only in the mirror: append it to the Sheet.
   - Both, different values: the Sheet wins; rewrite the mirror value and
     report `system.<key>: mirror "<old>" -> sheet "<new>"`.
6. **Dashboard.** Compute `shasum -a 256 dashboard/panels.yaml | cut -c1-16`
   (file missing: skip). Compare with `panels_hash` in `ops/system.yaml`.
   Different or absent: store the new hash in `ops/system.yaml` and the Sheet
   `system` tab (key `panels_hash`), and report
   `Needs you: dashboard panels changed; republish the artifact.` followed by
   the republish steps from `dashboard/README.md` if it exists, otherwise
   `republish dashboard/index.html`.
7. **Close and commit.** Skip this step and the next when invoked with
   `step=projection` (see Partial invocation). Otherwise `/close-run` with `skill: sync-mirror`,
   `model`/`effort` of the session, `status` (`ok`; `partial` when
   divergences remain or the Sheet was unreachable), a summary such as
   `Flushed 2, appended 3 mirror lines, 1 divergence, 4 skills, 1 agent. {"div":1}`,
   `commit_subject: ops: sync-mirror <YYYY-MM-DD>`, and state that this is a
   top-level run unless main-assistant invoked it (then main-assistant's own
   close commits). close-run writes the log line and commits.
8. **Push.** Done by close-run (its push procedure, `HEAD:<ops_branch>`
   when the branch only carries ops commits). Nothing to do here.
9. **Report** close-run's three lines, with the divergence list (max 10
   lines, then `+N more`) under `Needs you`.

## Partial invocation

`/sync-mirror step=projection` (used by manage-skill after creating or
updating a skill) runs only step 4 (ops/skills.yaml and the `skills` tab),
step 4b (ops/agents.yaml and the `agents` tab) and step 6 (panels hash),
writes no log line and makes no commit: the caller's close-run owns both.
`manage-agent` may call it the same way after building or updating an agent.

## Rules

- Never silently fix a divergence other than appending Sheet rows to the mirror
  and pulling inbox status changes from the Sheet (`references/compare.md`).
- One retry per connector call.
- Never edit `.claude/skills/`, `tasks/` or `agents/`.
