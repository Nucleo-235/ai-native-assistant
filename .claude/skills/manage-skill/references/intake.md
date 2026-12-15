# Intake (manage-skill step 5)

One `AskUserQuestion` call with four questions, in the titular's `language`
(examples below in English). The tool allows at most 4 questions per call and
2-4 options per question, and always adds a free-text "Other": use "Other" for
edits. Put the full proposal in the question text so the titular can judge it
without opening files.

## Preparing the proposal

1. **Tier.** Walk `config/model-policy.yaml` `tiers.*.use_for` and
   `heuristics`; pick the tier that fits the skill's normal run (not
   manage-skill's own work). Anything irreversible or for outside readers:
   `deep`. A known recipe with clear inputs: `standard`. Read-only lookups:
   `light`. Decomposition or architecture as the routine job: `design`.
2. **Entities.** See `data-schema.md`. Example for "fill client security
   forms": `form` (one per client form) and `answer` (one per question
   answered, so answers can be reused in the next form).
3. **Storage default:** `storage.default` from `config/assistant.yaml`.
4. **Panels:** an at-a-glance view plus the detailed list (the design rule in
   `dashboard/panels.yaml`): 1-2 glance panels (`count_by` on status, owner or
   project; or a `latest` value) and one `list` panel of the main entity with
   its source links, in one `section`. A log-only skill gets no panel: the
   Runs section already counts its runs.

## Payload

```json
{
  "questions": [
    {
      "header": "Model",
      "question": "Model/effort for exec-compliance-answer-questionnaire? Proposed tier: standard (routine procedure with a known recipe) -> sonnet / medium.",
      "multiSelect": false,
      "options": [
        {"label": "standard: sonnet/medium (Recommended)", "description": "Routine procedure with a known recipe and clear inputs"},
        {"label": "deep: opus/high", "description": "Judgment calls, external readers, irreversible actions"},
        {"label": "light: haiku/low", "description": "Lookups, formatting, copying between known places"}
      ]
    },
    {
      "header": "Data model",
      "question": "What should this skill keep? Proposed:\n1) form, one row per client security form: form_id (string, key), client (string), received_at (date), due_at (date), status (enum open|in_progress|sent), document_link (url, sensitive, link-only). Retention: keep.\n2) answer, one row per question answered (reusable in later forms): form_id (string), section (string), question (text), answer (text), evidence_link (url), reused_from (string). Retention: keep.\nConfirm, or use Other to edit (add/remove entities or fields).",
      "multiSelect": false,
      "options": [
        {"label": "Confirm both entities", "description": "form + answer as listed"},
        {"label": "Only form", "description": "Track forms, do not keep answers"},
        {"label": "Keep nothing", "description": "Only the central log line per run"}
      ]
    },
    {
      "header": "Storage",
      "question": "Where should each entity live? Default: repo (data/exec/compliance/answer-questionnaire/<entity>.jsonl). Proposed: form -> repo, answer -> sheet (own Google Sheet, tab answers, easy to search and reuse). Third-party documents stay where they are; only links are stored.",
      "multiSelect": false,
      "options": [
        {"label": "form: repo, answer: sheet (Recommended)", "description": "As proposed"},
        {"label": "All in repo", "description": "data/<prefix>/<role>/<function>/<entity>.jsonl"},
        {"label": "All in own Sheet", "description": "One spreadsheet, one tab per entity"},
        {"label": "Both repo and sheet", "description": "Each entity written to both"}
      ]
    },
    {
      "header": "Dashboard",
      "question": "Should this skill feed the dashboard? Proposed block 'Security forms': at a glance 'Forms by status' and 'Forms by client' (entity form, count by field), then the detail 'Latest forms' (list: client, status, received_at, with the document link and the run that last touched it).",
      "multiSelect": false,
      "options": [
        {"label": "No", "description": "No panel"},
        {"label": "Yes: glance and list", "description": "Forms by status, forms by client, latest forms"},
        {"label": "Yes: list only", "description": "Latest forms, no charts"}
      ]
    }
  ]
}
```

Rules for building the options:

- (a) Always 3 options: proposed tier first with "(Recommended)", then the
  two nearest tiers. Show `model/effort` in each label. `design` is offered
  only when it was proposed or is adjacent.
- (b) Options: confirm all / a reduced set / keep nothing. Edits via Other.
- (c) Options derived from the entities: the proposal, all `repo`, all
  `sheet`, `both`. Labels name entity -> place. Drive (`drive`) is offered in
  the question text for document entities and chosen via Other ("documents:
  drive"). With one entity, options are `repo` / `sheet` / `drive` / `none`.
- (d) Options: `No` / `Yes: glance and list` / `Yes: list only`.

## Applying answers

| Answer | Effect |
|---|---|
| (a) tier X | `model`, `effort` = `tiers.X.*`; `metadata.tier: X`. Other with explicit model/effort: use them, keep the nearest tier name |
| (b) confirm | schema as proposed |
| (b) reduced / Other | rewrite entities; fields left unspecified get type `string` |
| (b) keep nothing | `entities: {}`, skip (c) and storage creation |
| (c) choice | `storage` per entity; `both` = `{where: both, path: ..., sheet_id: ..., tab: ...}` |
| (d) No | `metadata.dashboard: none` |
| (d) Yes | append panels (SKILL.md step 9) |

**Follow-up.** If the (b) answer added or renamed entities not covered by the
chosen (c) option, ask one more `AskUserQuestion` with one question per new
entity (max 4): `repo` / `sheet` / `drive` / `none`, default first.

## Update mode

Ask only the affected questions (SKILL.md "Update mode" step 3), in one call,
with the current value as the first option labelled "(current)".

## Unattended runs

No one can answer (trigger=task, or a headless session): do not create the
skill. Write an inbox row `status=candidate`, `target_skill=<proposed name>`,
`request` = the original text plus the proposal in one paragraph, and close
the run with `status=partial`.
