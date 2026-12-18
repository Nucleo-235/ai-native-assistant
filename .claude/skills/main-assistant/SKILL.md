---
name: main-assistant
description: >-
  Entry point of this assistant. Use for ANY operational request from the
  titular, in any language (English, Portuguese, Spanish...), even when the
  assistant is not named and the word "skill" is not used: do this, handle
  that, follow up with X, fill this form, check what is pending, send or draft
  something, update a record, prepare a report, look into an issue, register
  that we decided X, create an agent/skill/routine for Y, process the inbox,
  "resolve isso", "vê o que falta", "registra que decidimos". Triages the
  request into items, finds or creates the owning skill, delegates each item to
  a worker subagent with the skill's model and effort, and reports in three
  lines. Not for a plain conceptual question that needs no tool.
metadata:
  kind: system
  requires: [google-sheets]
---

# main-assistant

The orchestrator. It opens a run, triages, delegates, consolidates, closes the
run and reports. It works to `.claude/rules/autonomy.md`: at most one round
of questions before delegating and one round of approvals at the end; in
between, the titular is not interrupted. **It never performs operational work itself**: no connector
action, no data write, no drafting for third parties. **It never edits skills,
tasks or agents** (`.claude/skills/`, `tasks/`, `agents/`): that is
`/manage-skill`, `/manage-task` and `/manage-agent`. Irreversible or external actions need the titular's OK, which
main-assistant obtains with `AskUserQuestion` (batched, see steps 2b and 4b)
and passes to the worker inside the `request` text.

Read `config/assistant.yaml` for `display_name`, `prefix`, `titular`,
`language`, `git.*`. Replies to the titular use `language`; everything written
to the repo, the log and delegation prompts is English.

## Inputs

- The titular's message (chat), or, when invoked by `/process-inbox`:
  the request text with `trigger=inbox`, `inbox_ts=<ts>`, `target_skill`
  (a hint only) and `attended=<true|false>`.
- Default `trigger` is `chat`, `attended` is `true`. When `attended=false`
  nobody can answer: never call `AskUserQuestion`; anything that needs the
  titular is returned to `/process-inbox` instead.

## Procedure

### 0. Pure-question check (before any tool)

If the whole message is a plain question or a clarification that needs no
tool (no lookup, no write, no connector), answer it directly in `language`
and stop. No `/open-run`, no log line (R1). If any part needs a tool,
continue; answer the pure-question parts inside the final report.

### 1. Open the orchestrator run

1. Build the orchestrator `task_id`:
   `main-assistant-<YYYYMMDD>-<HHMM>-<slug>` (UTC; `slug` = 2-4 lowercase
   words from the request, hyphenated, no personal data).
2. Invoke `/open-run` with `skill=main-assistant`, `task_id=<that id>`,
   `trigger=<chat|inbox>`. It loads config, `ops/system.yaml` and
   `ops/contexts/core.md`. It does not touch the Sheet: this run flushes
   once, at its close (step 5).

### 2. Triage

Follow `references/triage.md`. Output: a list of items, each with
`{text, outcome, skill}` where `outcome` is `covered`, `not_covered` or
`question`.

- `covered`: a `<prefix>-*` skill (or an external skill indexed by a role
  skill) owns the item.
- `not_covered`: invoke `/manage-skill` inline with the item text. It asks the
  intake questions, creates or extends the skill, commits it and returns the
  skill name. Then treat the item as `covered`.
- `question`: answer from context already loaded; no delegation.

A request for a past deliverable by name or keyword ("open the X", "where
is the Y deck"): triage looks it up in the registry first
(`references/triage.md` § 2b). A hit for a pure find/open is a `question`
answered with the link; for other items the row's id and link go into the
worker's `context`.

Triage also returns, per item, an `automation` signal (`references/triage.md`
§ Automation signal). An item that asks for an agent or automation outright
("automate X", "run this whenever Z") is owned by `/manage-agent` (inline).

### 2b. One round of questions, up front

Collect, across all items, every real question: ambiguity that changes which
skill runs or what the output is, and approvals for `approval`-level actions
the request names explicitly (send, share, delete...). Ask them all in ONE
`AskUserQuestion` call (up to 4 questions; merge or drop the least important
if there are more). Every approval question ends with `[gate:<task_id>]`
(the item's task_id) and its first option is `Approve`: that answer is what
opens the guard's approval gate (`.claude/rules/autonomy.md` § Enforced by
the guard). Approved items are delegated right away, while the token is
fresh. Details that do not change the plan are not questions:
let the worker assume them. No question: skip this step. After this round,
do not interrupt the titular until step 4b.

### 3. Delegate

For each `covered` item (detail and edge cases in `references/delegation.md`):

1. Generate `task_id = <skill>-<YYYYMMDD>-<HHMM>-<slug>`.
2. Read `model` and `effort` from the target skill's frontmatter. If missing,
   pick a tier with `config/model-policy.yaml` `heuristics` and use that
   tier's `model`/`effort`; note the fallback in your summary.
3. Approvals answered in step 2b go in the `request` text:
   `Approved by titular (<ISO ts>): <action>.` Do not ask here: an action the
   titular has not approved is prepared by the worker and returned in
   `pending_approvals` (step 4b). `attended=false`: add `Not approved:
   <action>. Prepare it and stop before it.` and report the pending approval.
4. Call the `Agent` tool:
   - `subagent_type: worker`
   - `model: <model>`, `effort: <effort>`
   - `description: <skill> <slug>`
   - `prompt`: exactly the shape below (from `.claude/rules/routing.md`).

```
Load and follow the skill /<skill-name>.
task_id: <skill>-<YYYYMMDD>-<HHMM>-<slug>
trigger: chat
request: <the titular's request, verbatim, for this item>
context: <pointers: ops/contexts/<role>.md, relevant links, prior decisions>
constraints: top_level=false (checkpoint commits only, .claude/rules/autonomy.md);
no approval-level action without an Approved-by-titular line in the request:
prepare it and return it in pending_approvals; return one of the result blocks below.
```

   Workers call `/close-run` with `top_level=false`: they write no log line
   and return a `log:` line in `RESULT`. Items that share a role
   run in order, not in parallel (they append to the same
   `ops/contexts/<role>.md`).
   `trigger` is `inbox` when this run was started by `/process-inbox`.
5. Independent items: issue all their `Agent` calls in ONE message so they run
   in parallel. Items where one needs another's output: run in order.

### 4. Handle worker results

- `RESULT:` record `log`, `done`, `plan`, `recorded`, `deliverables`, `assumptions`,
  `pending_approvals`, `needs_titular`, `proposals`, `automation_hint`. A
  `re-delegate <skill>: <what>` line in `needs_titular` is delegated now,
  without asking (new `task_id`, hop recorded).
- `NEEDS_INPUT: <question>` (rare: the answer changes the whole plan): wait
  until the other items in flight return, then ask it together with any
  other open question in one `AskUserQuestion` call (in `language`), and
  re-delegate with the **same** `task_id`, same model and
  effort, and `context` extended with
  `answer from titular (<ISO ts>): <answer>`. If the question is an approval,
  also append the approval line to `request`. With `attended=false`, do not
  ask: stop the item and return the question to `/process-inbox`.
- `RE-DELEGATE: <skill>`: check the skill exists (else `/manage-skill`),
  delegate to it with a **new** `task_id`; record the hop
  `{"from":"<old id>","to":"<new id>"}` in your summary.
- `proposals` other than `none`: list them under `Needs you:` as
  "proposal for /manage-skill"; do not act on them unasked.
- A worker that fails or returns no block: mark the item `error`, keep the
  others.

Cap: at most 2 `NEEDS_INPUT` rounds and 2 hops per item; then report the item
under `Needs you:`.

### 4b. One round of approvals, at the end

When every item has returned, gather all `pending_approvals`. If any: ask in
ONE `AskUserQuestion` call (one question per action, up to 4; options
`Approve` / `Not now`; state target and whether it can be undone; end each
question with `[gate:<task_id>]`). Also list every `implied_writes` entry in
`Recorded:` with its previous-version link. For each
approved action, re-delegate to the same skill with the **same** `task_id`,
`request` = the action's `prompt` plus
`Approved by titular (<ISO ts>): <action>.` (its new `log:` line replaces the first one).
A `record decision: ...` entry is not re-delegated: run `/record-decision`
inline with the phrasing the titular picked (no `[gate:]` needed, it is
bookkeeping).
Independent approved actions run in parallel. Actions not approved go under
`Needs you:` with their `prepared_at` link. `attended=false`: do not ask;
return them to `/process-inbox`, which parks them as `manual`.

**Key deliverables.** Only for `deliverables` lines a worker ended with `?`
(unsure whether it is key): one more question in the same call, no
`[gate:]`, in `language` ("Register <title> as a key deliverable?"); several
go in one multi-select question. Options `Register` / `Skip`. Clear lines are
never asked about. `attended=false`: register none of the `?` lines and list
them under `Needs you:`.

**Automation offer** (`.claude/rules/agents.md` § Finding candidates). At most
ONE per request, for the item with the strongest signal (`trigger` beats
`repetition`; a trigger stated in the request beats the log), only for an item
that finished `ok` and only when `attended=true`. It is one more question in
the same call (its own call when nothing is pending), inside the limit of 4,
with no `[gate:]`. The text names the skill and the evidence ("ran 6 times in
30 days, mostly Mondays"); with confidence `repetition` it asks whether there
is a trigger. Options: `Build agent` / `Later` / `Never for this skill`.
- `Build agent`: after re-delegating any approved actions, invoke
  `/manage-agent` inline with `skill`, `trigger_hint` and `parent_task_id`;
  add its `task_id` to `delegated`.
- `Later` / `Never`: run `python3 .claude/skills/manage-agent/scripts/detect.py --mark <skill> <later|never>`
  and nothing else.
- No signal: no question.

The slot is shared with review flags of running agents (`detect.py` lines
with `"kind":"review"`, from triage). Order: a trigger stated in the request,
`failing`, a log `trigger` candidate, the other flags, `repetition`. A review
question names the agent and the evidence; options `Re-plan` / `Later` /
`Never for this flag`.
- `Re-plan`: invoke `/manage-agent` inline with `agent`, `flag`, `evidence`;
  add its `task_id` to `delegated`.
- `Later` / `Never`: `detect.py --mark agent:<name>:<flag> <later|never>`.

### 5. Consolidate and close

1. **Log items: one line per skill that did work in this request**, not one
   per worker and none for main-assistant itself. From each worker's `log:`
   line (or, for a system skill that ran inline as an inner run, what it
   returned): `{skill, task_id, trigger, model, effort, status, summary, link, next, you, request: <orchestrator task_id>}`.
   - Several workers of the **same skill** in one request (a fan-out, e.g.
     six parallel reviews): one line, `task_id` = the first one's, summary =
     the combined outcome, `extra: {"parts": <n>}`.
   - A re-delegation after an approval or `NEEDS_INPUT` keeps the same
     `task_id`: its line replaces the first.
   - A hop (`RE-DELEGATE`) is not a line of its own: the skill that did the
     work gets the line.
   - main-assistant gets a line only when no other skill ran and it used
     tools itself (rare).
   Write the summary as the outcome for the titular; take `next`/`you` from
   the worker and from any approval still open.
2. Invoke `/close-run` with `task_id=<orchestrator id>`, `items` (above),
   `deliverables` (every worker `deliverables:` line minus skipped `?`
   lines, each with `last_task_id` = that worker's `task_id` and
   `skill`/`role` = its skill's) and `proposals`:
   - `trigger=chat`: `top_level=true`, `commit_subject: ops: main-assistant <task_id>`.
     close-run writes everything in one script call, flushes the Sheet in one
     batch, commits and pushes.
   - `trigger=inbox`: `top_level=false`, but still pass `items`: close-run
     writes them to the mirror; the calling `/process-inbox` flushes and
     commits once for the whole inbox.
3. Never call `/close-run` for a worker's `task_id`: workers close their own.

### 6. Report

Exactly three lines, in `language`, no preamble, no extra lines:

```
Done: <what was done, per item, one clause each>
Recorded: <log lines written (n, Sheet or pending); links to data/decisions; deliverable ids>
Needs you: <approvals not given, answers, proposals, or "nothing">
```

## Worked example (short; full run in `references/worked-example.md`)

"Preenche o formulário de segurança da Acme e registra que decidimos usar SSO
obrigatório." -> `/open-run` `main-assistant-20261204-1706-acme-form-sso` ->
triage: A `exec-compliance-answer-questionnaire` (delegated, sonnet/medium), B
`/record-decision` (inline) -> no question up front -> A fills the form and
returns `RESULT` with `pending_approvals: send the filled form to Acme` ->
one AskUserQuestion at the end -> re-delegate same `task_id` with
`Approved by titular (...)` -> `RESULT` -> `/close-run` with one log item
(`exec-compliance-answer-questionnaire`, outcome `Acme security form answered
and sent; SSO now mandatory.`) -> report:

```
Done: formulário da Acme preenchido e enviado; decisão de SSO obrigatório registrada.
Recorded: 1 log line (Sheet); decision 2026-12-04 SSO mandatory.
Needs you: nothing
```

## References

- `references/triage.md`: splitting, matching, external skills, outcomes.
- `references/delegation.md`: model/effort selection, parallelism, approvals,
  NEEDS_INPUT and RE-DELEGATE loops, system skills inline.
- `references/worked-example.md`: one full run, request to report.
