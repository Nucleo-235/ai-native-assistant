# A run, step by step

This is what happens when the titular writes
`fill the Acme security questionnaire` in chat, assuming the skills already
exist. Times are UTC; `exec` is the prefix.

## 1. Entry

- `UserPromptSubmit` hook resets the per-turn state and reminds the model of R1.
- The model calls `Skill(main-assistant)`. `PostToolUse` records it; the
  guard now allows other tools for this turn.

## 2. main-assistant opens its own run

`/open-run task_id=main-assistant-20261204-1830-acme-sec trigger=chat`

- Reads `config/assistant.yaml`, `ops/system.yaml`, `ops/contexts/core.md`.
- Detects the Sheets connector → mode `online`; flushes `ops/pending/` if any.

## 3. Triage

- Lists `.claude/skills/exec-*` and reads descriptions.
- Match: `exec-compliance-answer-questionnaire` (function skill, `model: sonnet`,
  `effort: medium`).

## 4. Delegation

Agent call: `subagent_type: worker`, `model: sonnet`, `effort: medium`, prompt:

```
Load and follow the skill /exec-compliance-answer-questionnaire.
task_id: exec-compliance-answer-questionnaire-20261204-1830-acme
trigger: chat
request: fill the Acme security questionnaire
context: ops/contexts/compliance.md; previous forms in data/exec/compliance/answer-questionnaire/form.jsonl
constraints: do not commit; do not take irreversible or external actions without
an explicit OK recorded in the request; return one of the result blocks below.
```

## 5. The worker runs the skill

1. `/open-run` with the given task_id; reads `data-schema.yaml`
   (entities `form`, `answer`).
2. Follows the procedure: finds the Acme form link, drafts answers reusing
   `answer` rows from earlier forms, writes the draft document on Drive
   (link only; the document itself is never stored here).
3. Writes data: one `form` row (`data/.../form.jsonl`), one `answer` row per
   question (its own Sheet tab `answers`).
4. `/close-run`:
   - appends a dated learning to `## Learnings` of `ops/contexts/compliance.md`;
   - no decision this time;
   - one log line, Sheet `log` then `ops/log/2026-12.jsonl`:

```json
{"ts":"2026-12-04T18:41:12Z","assistant":"Ada","skill":"exec-compliance-answer-questionnaire","task_id":"exec-compliance-answer-questionnaire-20261204-1830-acme","trigger":"chat","model":"sonnet","effort":"medium","status":"ok","summary":"Drafted 42 answers for Acme form, 31 reused from Globex 2025. {\"form_id\":\"acme-2026-12\",\"answers\":42,\"reused\":31}","link":"https://drive.google.com/...","pending_sync":false}
```

   - passes `top_level=false`, so no final commit (the delegation said so);
     on a work branch it may have made `ops: wip ...` checkpoint commits of
     its own files along the way (R10).
5. Returns:

```
RESULT:
done: drafted the Acme questionnaire (42 answers, 31 reused); document on Drive
plan: 1 free ok; 2 free ok; 3 implied ok; 4 approval prepared
recorded: exec-compliance-answer-questionnaire-20261204-1830-acme; log + data/.../form.jsonl + answers tab
assumptions: none
pending_approvals:
  - action: send the filled form to Acme
    reversible: no
    prepared_at: https://drive.google.com/...
    prompt: Send the filled Acme questionnaire to the requester by email.
needs_titular: review the 11 new answers
proposals: none
```

## 6. main-assistant closes

- `/close-run` for its own run with `top_level=true`, summary `Routed 1 item. {"delegated":["exec-compliance-answer-questionnaire-20261204-1830-acme"]}` and commit subject `ops: main-assistant main-assistant-20261204-1830-acme-sec`; close-run writes the log line and makes the single commit of `ops/` and `data/`.
- Replies, in the configured language:

```
Done: Acme questionnaire drafted (42 answers, 31 reused) and saved on Drive.
Recorded: log exec-compliance-answer-questionnaire-20261204-1830-acme; form + 42 answers stored.
Needs you: review the 11 new answers and send the form.
```

## Variations

- **No skill matches.** Step 3 calls `/manage-skill` inline; it asks the
  intake questions with one `AskUserQuestion`, writes the skill and its
  `data-schema.yaml`, creates the storage, commits `skill(...)`, and step 4
  proceeds.
- **Worker needs an approval.** It does not stop: it prepares the send,
  finishes the rest, closes the run and lists the send in
  `pending_approvals`. After all items return, main-assistant asks every
  pending approval in one `AskUserQuestion`, then re-delegates the approved
  ones with the same task_id and `Approved by titular (<ts>): ...`. One log
  line per task_id in the end (the re-delegation updates it).
- **Bookkeeping denied.** A Sheet or commit permission is refused mid-run:
  the run uses `ops/pending/` or a local commit and keeps going; nobody is
  asked (R4, R10).
- **Task run.** `claude -p "/exec-compliance-answer-questionnaire acme"` from
  launchd: no main-assistant; the skill itself opens and closes the run with
  `trigger=task`, commits once, and parks the "send" step in `inbox` as
  `manual` with a ready prompt because nobody can approve it.
- **Connector absent.** `open-run` reports `mirror-only`; `close-run` writes
  the mirror line with `pending_sync=true` and a copy in `ops/pending/`;
  the next online `open-run` or `/sync-mirror` appends it to the Sheet.
