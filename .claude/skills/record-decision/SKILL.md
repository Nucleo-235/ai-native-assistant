---
name: record-decision
description: >-
  Records a decision of the titular in ops/decisions.md (flushed to the
  central Sheet `decisions` tab by the owner's close-run), with a rationale
  link, and can revoke or archive an earlier one. Only decisions at the
  titular's level pass: a change of direction, policy, ownership, scope,
  budget or a standing rule for the assistant that someone will look for in
  months. Use when a run settles such a choice ("we decided X", "from now on
  Y", "drop the rule about Z"), and from /close-run when its `decision` input
  is set. Runs inline, also inside a worker's close-run (it then never asks).
  Not for implementation choices of a project (they stay in that project's
  own decision log), learnings, or procedure changes (manage-skill).
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  requires: []
---

# record-decision

Runs inline in the caller's context. In the main conversation it may ask the
titular; inside a worker it never asks (§ In a worker). If invoked as a run
of its own (not from close-run), open with `/open-run` (skill
`record-decision`) and close with `/close-run`. All writes go through
`.claude/skills/close-run/scripts/bookkeep.py`; the owner's close-run flushes
them to the Sheet.

## Inputs

| Input | Required | Default |
|---|---|---|
| `decision` | yes | one English sentence, imperative or declarative |
| `skill` | yes | the skill the decision belongs to |
| `task_id` | yes | the current run's task_id (names pending files) |
| `rationale` / `rationale_link` | no | `""` |
| `source_of_record` | no | where a project keeps its own decisions (repo path or URL) |
| `revoke` | no | text or date+skill of an earlier decision to revoke |

## Bar: is this a decision for this log?

This log is the titular's decision record: short, high-level, read months
later. Record a decision only when **all three** hold:

1. **The titular's level.** It changes direction, policy, ownership, scope,
   budget, priorities, a vendor or tool choice, or a standing rule for how the
   assistant works ("research reports are written in English").
2. **It binds later work.** Future runs or people must respect it.
3. **Someone will look for it here.** Without opening the project's files.

Not recorded here:

- **Implementation choices inside a project** (data model, rules, ports,
  libraries, ticket scope, UI details, D-numbered project decisions). They
  live in the project's own decision log (`source_of_record`). At most, one
  **milestone pointer** per milestone (a sprint closed, a scope approved):
  `<project>: <milestone> settled (<first>-<last> in <source>)`, rationale
  link = the project's decision log.
- Learnings about how a skill works (close-run, role context).
- Things that only restate what a skill or rule already says.

Fails the bar: record nothing and return
`decision: skipped (<reason>; keep it in <source_of_record or "the run's output">)`.
Never ask the titular whether to record a decision that fails the bar.

## Procedure

1. **Bar.** Apply § Bar. Several project decisions of one run collapse into
   one milestone pointer, or nothing.
2. **Clarity.** The decision must say what changes, for which scope and from
   when. Unclear, or it contradicts an `active` line in `ops/decisions.md`
   without a `revoke`: in the main conversation ask one AskUserQuestion with
   2 to 4 phrasings (plus "revoke the old one"); in a worker, § In a worker.
3. **Rationale.** Longer than two sentences: write it to
   `ops/decisions/<YYYY-MM-DD>-<slug>.md` (title `# <decision>`, rationale,
   `task_id`) and use that path as `rationale_link`. Links only.
4. **Write**, one call:
   `echo '{"decisions":[{"skill":"<skill>","decision":"<text>","rationale_link":"<link>","task_id":"<task_id>"}]}' | python3 .claude/skills/close-run/scripts/bookkeep.py write`
   With `revoke`, add to the same batch
   `"revoke":[{"date":"<date>","skill":"<skill>","decision":"<start of its text>","status":"revoked","task_id":"<task_id>"}]`.
   `status: archived` instead of `revoked` moves a line out of the active
   record without reversing it (it now lives in its project's log). The
   script rewrites the mirror line and queues the Sheet update; more than one
   match is reported in `warnings`: ask which (main conversation) or return
   it as `decision_pending` (worker).
5. **Return** one line:
   `decision: <date> · <skill> · <status> · <decision> -> mirror (flushed at close)`
   plus `revoked: <date> · <decision>` when step 4 revoked one.

## In a worker

Subagents cannot ask the titular, and recording must not stop the work
(`.claude/rules/autonomy.md`):

1. Passes the bar, is clear and is backed by the titular (the request or
   `context` carries `Approved by titular (<ts>)` or
   `answer from titular (<ts>)` for it, or the titular's own words state it):
   record it (steps 3 to 5).
2. Passes the bar but is unclear, contradicts an `active` line or is not
   backed by the titular: record nothing; return
   `decision_pending: <decision> | <what is unclear> | <2-4 phrasings>`. The
   worker lists it under `pending_approvals` (`record decision: <decision>`).
3. Fails the bar: skipped, as in § Bar. Nothing goes to `pending_approvals`.

## Rules

- Never delete a decision; revoke or archive it.
- One decision per call, except a milestone pointer that replaces several.
- No commit here: the owner's close-run commits `ops/`.
