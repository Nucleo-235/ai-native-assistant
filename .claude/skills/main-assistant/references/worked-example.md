# Worked example (main-assistant)

Full run, request to report. Prefix `exec`, language `pt-BR`.

Request (pt-BR, prefix `exec`): "Preenche o formulário de segurança da Acme e
registra que decidimos usar SSO obrigatório."

1. Step 0: needs tools. `task_id`
   `main-assistant-20261204-1706-acme-form-sso`; `/open-run` trigger=chat.
2. Triage: item A "fill Acme security form" -> `exec-compliance-answer-questionnaire`
   (description matches "security questionnaire"); item B "record decision
   mandatory SSO" -> `/record-decision` (system, run inline after A returns,
   not delegated).
3. Delegation A (frontmatter `model: sonnet`, `effort: medium`):

```
Load and follow the skill /exec-compliance-answer-questionnaire.
task_id: exec-compliance-answer-questionnaire-20261204-1706-acme-form
trigger: chat
request: Preenche o formulário de segurança da Acme
context: ops/contexts/compliance.md; form link from the titular: <drive link>
constraints: top_level=false (checkpoint commits only, .claude/rules/autonomy.md);
no approval-level action without an Approved-by-titular line in the request:
prepare it and return it in pending_approvals; return one of the result blocks below.
```

4. Worker fills the form, closes its run and returns `RESULT` with
   `pending_approvals: send the filled form to Acme`. Meanwhile
   `/record-decision` runs inline. When both are done: one `AskUserQuestion`
   -> "Approve" -> re-delegate same `task_id`, `request` = the action's
   `prompt` + `Approved by titular (2026-12-04T17:12:00Z): send the filled
   form to Acme.` -> `RESULT` with a new `log:` line for the same `task_id`.
5. `/close-run` with `top_level=true` and one log item:
   `{"skill":"exec-compliance-answer-questionnaire","task_id":"exec-compliance-answer-questionnaire-20261204-1706-acme-form","status":"ok","summary":"Acme security form answered (42 answers, 30 reused) and sent.","next":"","request":"main-assistant-20261204-1706-acme-form-sso"}`.
   The SSO decision passed the bar (a policy) and was written by
   `/record-decision`. One `bookkeep.py write`, one batched flush (log and
   decisions appends), commit `ops: main-assistant
   main-assistant-20261204-1706-acme-form-sso`, push.
6. Report:

```
Done: formulário da Acme preenchido (42 respostas, 30 reaproveitadas) e enviado; decisão de SSO obrigatório registrada.
Recorded: 1 log line (Sheet); decision 2026-12-04 SSO mandatory.
Needs you: nothing
```

