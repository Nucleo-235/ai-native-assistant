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
constraints: do not commit; do not take irreversible or external actions without
an explicit OK recorded in the request; return one of the result blocks below.
```

4. Worker returns `NEEDS_INPUT: Send the filled form to Acme now?` ->
   `AskUserQuestion` -> "yes" -> re-delegate same `task_id`, `request` +
   `Approved by titular (2026-12-04T17:12:00Z): send the filled form to Acme.`
   -> `RESULT`.
5. `/close-run` summary: `Filled and sent Acme form; recorded SSO decision.
   {"delegated":["exec-compliance-answer-questionnaire-20261204-1706-acme-form",
   "record-decision-20261204-1714-sso"]}`; commit `ops: main-assistant
   main-assistant-20261204-1706-acme-form-sso`.
6. Report:

```
Done: formulário da Acme preenchido (42 respostas, 30 reaproveitadas) e enviado; decisão de SSO obrigatório registrada.
Recorded: main-assistant-20261204-1706-acme-form-sso; exec-compliance-answer-questionnaire-20261204-1706-acme-form; decisions 2026-12-04.
Needs you: nothing
```

