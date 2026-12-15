# Delegation (main-assistant steps 3 and 4)

## Who runs where

| Skill kind | How | Why |
|---|---|---|
| `role`, `function` (`<prefix>-*`) | `Agent` tool, `subagent_type: worker` | isolation, per-skill model/effort |
| `system` (`manage-skill`, `manage-task`, `manage-agent`, `record-decision`, `process-inbox`, `sync-mirror`, `setup-assistant`) | `Skill(...)` inline, in main-assistant's context | needs `AskUserQuestion`; subagents cannot ask |

Never delegate a system skill to a worker. (A worker's own `/close-run` may call `/record-decision`, which then
never asks: see its § In a worker.) Never run a `<prefix>-*` skill
inline.

## task_id

`<skill>-<YYYYMMDD>-<HHMM>-<slug>`, UTC, e.g.
`exec-compliance-answer-questionnaire-20261204-1706-acme-form`.

- `slug`: 2-4 lowercase words, hyphenated, no names of people, no emails.
- Two items for the same skill in the same minute: suffix `-2`, `-3`.
- Same `task_id` on re-delegation after `NEEDS_INPUT`; new `task_id` on
  `RE-DELEGATE`.
- Inline system skills (`/manage-skill`, `/manage-agent`, `/record-decision`, ...) get their own
  `task_id` with their own name as `<skill>`; include it in `delegated`.

## Model and effort

1. Read the target `SKILL.md` frontmatter: `model`, `effort`.
2. Both present: use them as-is. Frontmatter is the single source at run time;
   `metadata.tier` is informational.
3. Missing (legacy or hand-made skill): apply `config/model-policy.yaml`
   `heuristics` top to bottom, first `if` that matches gives the tier; take
   `tiers.<tier>.model` and `.effort`. Mention `"fallback_tier":"<tier>"` in
   the orchestrator summary and list "add model/effort to <skill>" as a
   proposal under `Needs you:`.
4. Never raise or lower the declared values on your own. If the titular asks
   for a different model for one run, pass it and note it in the summary.

## Agent call

```json
{
  "subagent_type": "worker",
  "model": "sonnet",
  "effort": "medium",
  "description": "answer-questionnaire acme-form",
  "prompt": "Load and follow the skill /exec-compliance-answer-questionnaire.\ntask_id: exec-compliance-answer-questionnaire-20261204-1706-acme-form\ntrigger: chat\nrequest: Fill the Acme security form\ncontext: ops/contexts/compliance.md; form link: <link>\nconstraints: top_level=false (checkpoint commits only, .claude/rules/autonomy.md);\nno approval-level action without an Approved-by-titular line in the request:\nprepare it and return it in pending_approvals; return one of the result blocks below."
}
```

Field rules:

- `request`: the titular's words for this item, verbatim (original language).
  Approval lines are appended after them, never rewritten into them.
- `context`: pointers only, separated by `; `: `ops/contexts/<role>.md`
  (from `metadata.context`), links the titular gave, relevant entries from
  `ops/decisions.md` (quote the line), outputs of items this one depends on,
  and `answer from titular (<ts>): ...` lines. No personal data beyond what
  the titular wrote; links rather than document contents.
- `constraints`: verbatim, never edited.

## Parallelism

- Independent items: all `Agent` calls in a single assistant message.
- Dependent items (`depends_on`): wait for the producer's `RESULT`, put its
  relevant output in the consumer's `context`, then delegate.
- Inline system skills run sequentially, after the parallel batch unless an
  item depends on them (e.g. `/manage-skill` must finish before delegating to
  the skill it creates).

## Approvals (irreversible or external actions)

Irreversible or external: sending messages or email, publishing, deleting,
paying, creating accounts, granting or revoking access, signing, submitting
forms to third parties, pushing to shared systems.

Levels and batching: `.claude/rules/autonomy.md`.

1. The request names the action explicitly ("manda o e-mail para a Acme"):
   ask it in the single up-front round (step 2b), stating the action, the
   target and whether it can be undone. Options: `Approve` /
   `Prepare only` / `Cancel item`.
2. Approve: append to `request`
   `Approved by titular (<ISO ts>): <action> to <target>.`
3. Prepare only, or not named in the request: delegate without an approval
   line. The worker prepares the action, finishes everything else, and
   returns it in `pending_approvals`.
4. At the end (step 4b), ask all pending approvals in one call; re-delegate
   each approved one with the same `task_id`, its `prompt` as `request`, and
   the approval line.
5. main-assistant never takes the action itself, even after approval.

The automation offer (`.claude/rules/agents.md` § Finding candidates) is not
an approval: it rides in the same end-of-run call (its own call when nothing
is pending), counts toward the limit of 4 questions and carries no
`[gate:]`. `Build agent` runs `/manage-agent` inline after any approved
actions were re-delegated.

## NEEDS_INPUT loop

Rare by design: only when the answer changes the whole plan. Ask it after
the other in-flight items return, batched with any other open question.

```
worker -> NEEDS_INPUT: <question>
main-assistant -> AskUserQuestion(<question in titular's language>)
main-assistant -> Agent(same task_id, same model/effort,
                        context += "; answer from titular (<ts>): <answer>",
                        request += approval line if it was an approval)
```

Max 2 rounds per item, then report it under `Needs you:` with the open
question. When there is nobody to ask (started by `/process-inbox` in a task
run), do not ask: return `{"task_id":..., "needs_input": "<question>"}` to
`/process-inbox`, which parks it as `manual`.

## RE-DELEGATE

```
worker -> RE-DELEGATE: <skill> \n <why>
```

1. Verify `.claude/skills/<skill>/SKILL.md` exists; if not, `/manage-skill`.
2. Delegate with a new `task_id`, `context` += `re-delegated from <old id>: <why>`.
3. Summary gets `"hops":[{"from":"<old id>","to":"<new id>"}]`.
4. The old `task_id` has no log line unless the worker closed it; that is
   expected (it did no work).
5. Max 2 hops per item; a loop back to a skill already tried stops the item.

## Result consolidation

From each `RESULT` keep `done`, `plan`, `recorded`, `assumptions`,
`pending_approvals`, `needs_titular`, `proposals`, `automation_hint`.
Assumptions worth the
titular's eye go in `Done:` as a short "(assumed: ...)" clause.
`Done:` concatenates `done` clauses (shortened); `Recorded:` lists task_ids
and links from `recorded`; `Needs you:` merges `needs_titular` and
`proposals` (prefixed "proposal:") or says "nothing".
