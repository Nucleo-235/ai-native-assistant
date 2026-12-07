---
name: record-decision
description: >-
  Records a decision of the titular or of a skill in the central Sheet
  `decisions` tab and its mirror ops/decisions.md, with a rationale link, and
  can revoke an earlier decision. Use when a run settles a choice that later
  runs must respect ("we decided X", "from now on Y", "drop the rule about Z"),
  and from /close-run when its `decision` input is set. Runs inline, also
  inside a worker's close-run (it then never asks). Not for learnings (close-run writes those to the role context) or
  for procedure changes (inbox candidates for manage-skill).
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  requires: [google-sheets]
---

# record-decision

Runs inline in the caller's context. In the main conversation it may ask the
titular. Inside a worker (called by the worker's `/close-run`) it never asks:
see § In a worker. If invoked as a
run of its own (not from close-run), open with `/open-run` (skill
`record-decision`) and close with `/close-run`. Sheet mechanics:
`.claude/skills/close-run/references/sheet-io.md`.

## Inputs

| Input | Required | Default |
|---|---|---|
| `decision` | yes | one English sentence, imperative or declarative |
| `skill` | yes | the skill the decision belongs to |
| `task_id` | yes | the current run's task_id (names pending files) |
| `rationale` / `rationale_link` | no | `""` |
| `status` | no | `active` |
| `revoke` | no | text or date+skill of an earlier decision to revoke |

## Procedure

1. **Clarity check.** The decision must say what changes, for which scope
   (skill/role), and from when. If any of the three is unclear, or it
   contradicts an `active` line in `ops/decisions.md` without a `revoke`, ask
   the titular one AskUserQuestion with 2 to 4 concrete phrasings (plus
   "revoke the old one"). Otherwise do not ask. In a worker: do not ask;
   follow § In a worker.
2. **Rationale.** If the rationale is longer than two sentences, write it to
   `ops/decisions/<YYYY-MM-DD>-<slug>.md` (title line `# <decision>`, then the
   rationale and the `task_id`) and use that repo path as `rationale_link`.
   Two sentences or less: no file; put a link if given, else `""`. Links only:
   no personal data or document contents.
3. **Row.** `{"date": "<YYYY-MM-DD UTC>", "skill": ..., "decision": ..., "rationale_link": ..., "status": "active"}`.
   Strip ` · ` from the decision text (it is the mirror separator).
4. **Write.** Mode `online`: `append_values` on `decisions!A:E` (one retry).
   Then append the mirror line to `ops/decisions.md`:
   `- 2026-12-04 · acme-it-support · active · Laptops are reimaged, never repaired, after a malware alert. · ops/decisions/2026-12-04-reimage-on-malware.md`
   (remove the `No decisions yet.` line first if present).
   Failure, denied tool call or `mirror-only` (never ask about it): write the same mirror line and
   `ops/pending/<task_id>.decisions.json` (`op: append`; counter suffix if the
   file exists).
5. **Revoke (if `revoke` is set).** Find the target line in
   `ops/decisions.md` (match date+skill, or decision text; more than one
   match: ask the titular which). Rewrite its status field to `revoked` in
   place. In the Sheet, `get_values` on `decisions!A:E`, find the row with the
   same date, skill and decision, `update_values` its row with
   `status=revoked`. Failure or offline: pending file with `op: update`,
   `key: {date, skill, decision}`, `row` = the full revoked row.
6. **Return** one line to the caller:
   `decision: <date> · <skill> · <status> · <decision> -> <Sheet|mirror (pending)>`
   plus `revoked: <date> · <decision>` when step 5 ran.

## In a worker

Subagents cannot ask the titular, and recording must not stop the work
(`.claude/rules/autonomy.md`). Inside a worker:

1. The decision passes the clarity check and is backed by the titular (the
   request or `context` carries `Approved by titular (<ts>)` or
   `answer from titular (<ts>)` for it, or the titular's own words state it):
   record it normally (steps 2 to 5).
2. Otherwise (unclear, contradicts an `active` line, or not backed by the
   titular): record nothing. Return it to close-run as
   `decision_pending: <decision> | <what is unclear or which line it contradicts> | <2-4 phrasings>`.
   The worker lists it under `pending_approvals` (action
   `record decision: <decision>`), so main-assistant asks it in the single
   round at the end and records the approved phrasing with `/record-decision`
   inline. The rest of the run is not affected.

## Rules

- Never delete a decision; revoke it.
- One decision per call. A run with two decisions calls this twice.
- No commit here: the top-level close-run commits `ops/`.
