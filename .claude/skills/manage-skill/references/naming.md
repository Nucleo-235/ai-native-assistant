# Naming (manage-skill step 2)

## Pattern

| Kind | Name | Folder |
|---|---|---|
| role | `<prefix>-<role>` | `.claude/skills/<prefix>-<role>/` |
| function | `<prefix>-<role>-<function>` | `.claude/skills/<prefix>-<role>-<function>/` |

- Lowercase ASCII letters, digits, hyphens. No `:`, `_`, spaces, accents.
- `<prefix>` from `config/assistant.yaml` `assistant.prefix`.
- Whole name at most 64 characters.
- The role/function split is in `metadata.kind`, `metadata.role`,
  `metadata.function`; never parse it from the name.

## Choosing the role

A role is a hat the titular wears or delegates: a stable area with its own
context, people and systems. Name it as a noun phrase, 1-3 words:

| Good | Avoid |
|---|---|
| `compliance`, `it-support`, `vendor-mgmt`, `people-ops`, `finance-ops` | `misc`, `helper`, `tasks`, a person's name, a client name |

Prefer an existing role whose scope covers the area. A new role is justified
when the area has its own context file worth keeping (`ops/contexts/<role>.md`).

## Choosing the function

A function is one repeatable procedure: verb + object, 2-4 words.

| Good | Avoid |
|---|---|
| `answer-questionnaire`, `renew-licences`, `weekly-report`, `triage-help-tech` | `forms` (no verb), `do-stuff`, `acme-form` (one client) |

Create a function skill only when the titular or a task will call it
directly. A one-off or a variant: `references/<variant>.md` in the role skill.

## Examples (prefix `exec`)

| Request | Result |
|---|---|
| "Fill the Acme security questionnaire" (no compliance skills yet) | role `exec-compliance` + function `exec-compliance-answer-questionnaire` |
| "Fill the Beta questionnaire too" (function exists) | no change; delegate |
| "Every Monday, summarise open tickets" | function `exec-it-support-weekly-report`; then `/manage-task` for the schedule |
| "Check whether the design-tool licence renews this month" (one-off, vendor role exists) | no change; delegate to `exec-vendor-mgmt` |
| "Use my investigate-issue skill for incidents" | index `investigate-issue` under `## Reused skills` of `exec-it-support` |

## Collisions

- Name already taken by a different procedure: add a qualifier to the
  function (`answer-questionnaire-vendor`), never reuse the folder.
- A name equal to a system skill or an external skill: change it; skill names
  must be unique across everything the session loads.
- Renaming a skill: create the new folder, mark the old one
  `status: retired` in the projection via `/sync-mirror`, update tasks via
  `/manage-task`; never delete history in `ops/` or `data/`.
