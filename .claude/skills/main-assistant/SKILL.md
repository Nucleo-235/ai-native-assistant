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
run and reports. **It never performs operational work itself**: no connector
action, no data write, no drafting for third parties. **It never edits skills
or tasks** (`.claude/skills/`, `tasks/`): that is `/manage-skill` and
`/manage-task`. Irreversible or external actions need the titular's OK, which
main-assistant obtains with `AskUserQuestion` and passes to the worker inside
the `request` text.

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
   `trigger=<chat|inbox>`. It loads config, `ops/system.yaml`,
   `ops/contexts/core.md` and flushes `ops/pending/`.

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

If an item is ambiguous enough that you cannot pick a skill or write a
complete request, ask the titular once with `AskUserQuestion` before
delegating.

### 3. Delegate

For each `covered` item (detail and edge cases in `references/delegation.md`):

1. Generate `task_id = <skill>-<YYYYMMDD>-<HHMM>-<slug>`.
2. Read `model` and `effort` from the target skill's frontmatter. If missing,
   pick a tier with `config/model-policy.yaml` `heuristics` and use that
   tier's `model`/`effort`; note the fallback in your summary.
3. If the item implies an irreversible or external action (send, publish,
   delete, pay, grant access, sign) and the titular has not explicitly
   approved it in this conversation, ask with `AskUserQuestion` first
   (`attended=false`: delegate with `Not approved: <action>. Prepare it and
   stop before it.` and report the pending approval). Put the
   approval in the `request` text: `Approved by titular (<ISO ts>): <action>.`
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
constraints: do not commit; do not take irreversible or external actions without
an explicit OK recorded in the request; return one of the result blocks below.
```

   Workers call `/close-run` with `top_level=false`. Items that share a role
   run in order, not in parallel (they append to the same
   `ops/contexts/<role>.md`).
   `trigger` is `inbox` when this run was started by `/process-inbox`.
5. Independent items: issue all their `Agent` calls in ONE message so they run
   in parallel. Items where one needs another's output: run in order.

### 4. Handle worker results

- `RESULT:` record `done`, `recorded`, `needs_titular`, `proposals`.
- `NEEDS_INPUT: <question>`: ask the titular with `AskUserQuestion` (in
  `language`), then re-delegate with the **same** `task_id`, same model and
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

### 5. Consolidate and close

1. Collect every delegated `task_id` (including hops and manage-skill runs).
2. Status: `ok` if all items returned `RESULT` with nothing failed; `partial`
   if some items failed or wait on the titular; `error` if none succeeded.
3. Invoke `/close-run` with `task_id=<orchestrator id>`, `status`, and
   `summary` = one English sentence followed by the JSON
   `{"delegated":["<task_id>", ...]}` (add `"hops":[...]` when any).
   - `trigger=chat`: pass `top_level=true` and
     `commit_subject: ops: main-assistant <task_id>`; close-run commits
     `ops/` and `data/` once when `git.auto_commit` is true.
   - `trigger=inbox`: pass `top_level=false`; the calling `/process-inbox`
     commits.
4. Never call `/close-run` for a worker's `task_id`: workers close their own.

### 6. Report

Exactly three lines, in `language`, no preamble, no extra lines:

```
Done: <what was done, per item, one clause each>
Recorded: <orchestrator task_id; delegated task_ids; links to data/decisions>
Needs you: <approvals, answers, proposals, or "nothing">
```

## Worked example (short; full run in `references/worked-example.md`)

"Preenche o formulário de segurança da Acme e registra que decidimos usar SSO
obrigatório." -> `/open-run` `main-assistant-20261204-1706-acme-form-sso` ->
triage: A `exec-compliance-answer-questionnaire` (delegated, sonnet/medium), B
`/record-decision` (inline) -> A returns `NEEDS_INPUT: Send the filled form
to Acme now?` -> AskUserQuestion -> re-delegate same `task_id` with
`Approved by titular (...)` -> `RESULT` -> `/close-run` with
`{"delegated":[...]}` -> report:

```
Done: formulário da Acme preenchido e enviado; decisão de SSO obrigatório registrada.
Recorded: main-assistant-20261204-1706-acme-form-sso; exec-compliance-answer-questionnaire-20261204-1706-acme-form; decisions 2026-12-04.
Needs you: nothing
```

## References

- `references/triage.md`: splitting, matching, external skills, outcomes.
- `references/delegation.md`: model/effort selection, parallelism, approvals,
  NEEDS_INPUT and RE-DELEGATE loops, system skills inline.
- `references/worked-example.md`: one full run, request to report.
