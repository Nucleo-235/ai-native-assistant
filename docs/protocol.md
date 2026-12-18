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
- Counts `ops/pending/` files. No Sheet call: the Sheet is written once, at
  the end of the request.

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

1. `/open-run` with the given task_id and `top_level=false`; reads `data-schema.yaml`
   (entities `form`, `answer`).
2. Follows the procedure: finds the Acme form link, drafts answers reusing
   `answer` rows from earlier forms, writes the draft document on Drive
   (link only; the document itself is never stored here).
3. Writes data: one `form` row (`data/.../form.jsonl`), one `answer` row per
   question (its own Sheet tab `answers`).
4. `/close-run` with `top_level=false` (an inner run):
   - one learning passes the bar (Acme's portal rejects answers over 500
     characters: it changes how the skill writes next time) and goes to
     `ops/contexts/compliance.md` through `bookkeep.py write`;
   - no decision this time;
   - **no log line and no Sheet call**: it returns the `log:` fields;
   - no final commit; on a work branch it may have made `ops: wip ...`
     checkpoint commits of its own files along the way (R10).
5. Returns:

```
RESULT:
log: partial | Acme questionnaire drafted: 42 answers, 31 reused; 11 new ones need review before sending. | next=titular reviews 11 answers and approves the send | you=true | link=https://drive.google.com/...
done: drafted the Acme questionnaire (42 answers, 31 reused); document on Drive
plan: 1 free ok; 2 free ok; 3 implied ok; 4 approval prepared
recorded: exec-compliance-answer-questionnaire-20261204-1830-acme; log + data/.../form.jsonl + answers tab
deliverables: acme-security-questionnaire | Acme security questionnaire 2026 | gdoc | https://docs.google.com/... | proposed | confidential=false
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

- `/close-run` for its own run with `top_level=true`, one log item (the
  worker's skill, not main-assistant) and commit subject
  `ops: main-assistant main-assistant-20261204-1830-acme-sec`. One
  `bookkeep.py write` puts the line in `ops/log/2026-12.jsonl`:

```json
{"ts":"2026-12-04T18:41:12Z","assistant":"Ada","skill":"exec-compliance-answer-questionnaire","task_id":"exec-compliance-answer-questionnaire-20261204-1830-acme","trigger":"chat","model":"sonnet","effort":"medium","status":"partial","summary":"Acme questionnaire drafted: 42 answers, 31 reused; 11 new ones need review before sending. {\"next\":\"titular reviews 11 answers and approves the send\",\"you\":true,\"request\":\"main-assistant-20261204-1830-acme-sec\",\"session\":\"https://claude.ai/code/session_...\"}","link":"https://drive.google.com/...","pending_sync":false}
```

  The line stays in the repo (a chat run never reaches the Sheet), and so
  does the `proposed` deliverable. Nothing is queued, so there is no flush:
  zero connector calls. One commit of `ops/` and `data/` follows. When the
  titular later confirms the questionnaire, that deliverable (now
  `confirmed`) is queued and flushed with the next owner close.
  The worker's `deliverables:` line goes in the same write, so close-run upserts
  `acme-security-questionnaire` in the `deliverables` tab and
  `ops/deliverables.jsonl` with `last_task_id` = the worker's task_id. Weeks
  later, "open the Acme questionnaire" is found there first.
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
  line per skill in the end: the re-delegation's `log:` replaces the first.
- **Fan-out.** Six workers of the same skill in one request (parallel
  reviews) give one log line with `{"parts":6}` and the combined outcome.
- **Bookkeeping denied.** A Sheet or commit permission is refused mid-run:
  the run uses `ops/pending/` or a local commit and keeps going; nobody is
  asked (R4, R10).
- **Task run.** `claude -p "/exec-compliance-answer-questionnaire acme"` from
  launchd: no main-assistant; the skill itself opens and closes the run with
  `trigger=task`, commits once, and parks the "send" step in `inbox` as
  `manual` with a ready prompt because nobody can approve it.
- **Connector absent.** `close-run` skips the flush: queued rows (inbox,
  decisions, confirmed deliverables, task log lines) stay in `ops/pending/`; the next owner
  close with the connector, or `/sync-mirror`, flushes them in one batch.
- **Weekly summary.** `/digest` (or a weekly task running it) turns the
  week's lines into "waiting on you / stuck / delivered / decided" in
  `ops/digests/`; the dashboard's This week card shows the same.

## An agent, from offer to first run

Example: `exec-finance-reconcile-invoices` ran from chat four Mondays in a row.

1. **Detect.** In the fourth run's end round, main-assistant reads
   `detect.py`'s report: the skill ran from chat four times in 30 days, always
   on a Monday. The worker's `automation_hint` says the same.
2. **Offer.** One extra question in the approval round (no `[gate:]`, not an
   approval): `Build agent` / `Later` / `Never for this skill`. The titular
   picks `Build agent`; the answer goes to `ops/agent-offers.jsonl`.
3. **Intake.** `/manage-agent` runs inline and asks only what is open: the
   trigger is every Monday 08:00, the process is the existing skill, the
   output lands in `inbox`, the volume is about 40 invoices.
4. **Plan.** The `agent-planner` subagent (design tier) writes
   `agents/weekly-invoice-reconcile/plan.md` and returns a short block with
   plan A (AI-full: the skill on a schedule, every run costs tokens) and
   plan B (deterministic-first: a script matches invoices to bank lines, the
   model only reads the mismatches).
5. **Choice.** One question with both plans side by side: cost per run, build
   effort, credentials, review load. The titular picks B, mode `hybrid`. The
   pick also approves the skill intake the plan proposes.
6. **Build.** The `agent-builder` subagent (standard tier) writes the
   scripts. `manage-agent` calls `/manage-skill` and `/manage-task`
   pre-answered, runs `validate.py`, and makes one commit,
   `agent(weekly-invoice-reconcile): ...`, on branch `agent/weekly-invoice-reconcile`,
   with a pull request.
7. **Draft.** The agent is `status: draft` and its task is `enabled: false`.
   The reply says what was built and that nothing runs yet.
8. **Turn it on.** Later the titular says "turn it on in shadow". That is a
   new request: `/manage-agent` sets `status: shadow` and enables the task.
   Outputs go to `inbox` for review only.
9. **First run.** Monday 08:00 the script collects the data, finds work and
   calls `claude -p "/exec-finance-reconcile-invoices agent=weekly-invoice-reconcile ..."`.
   The skill run writes the single log line (`trigger=task`). Anything
   external, such as emailing a supplier, becomes an inbox row with
   `status=manual`.
10. **Move to active.** After a few clean weeks the titular asks for
    `active`. `manage-agent` updates the status and the agent keeps running;
    pause or retire is the same kind of request.
11. **Review.** Weeks later the scorecard flags it `gate`: most runs had
    nothing to do. At the end of a request `main-assistant` offers to
    re-plan it (`Re-plan` / `Later` / `Never for this flag`). On `Re-plan`,
    `/manage-agent` sends the evidence to the planner, the titular picks
    between two new plans, and the agent is rebuilt as an update.
