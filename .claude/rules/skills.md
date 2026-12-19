---
paths:
  - ".claude/skills/**"
  - "templates/skills/**"
---

# Skill rules (R6 in detail)

## Naming

| Kind | Name | Example | Lives in |
|---|---|---|---|
| system | `<name>` (no prefix) | `main-assistant`, `open-run` | `.claude/skills/<name>/` |
| role | `<prefix>-<role>` | `exec-compliance` | `.claude/skills/<prefix>-<role>/` |
| function | `<prefix>-<role>-<function>` | `exec-compliance-answer-questionnaire` | `.claude/skills/<prefix>-<role>-<function>/` |

Lowercase letters, digits and hyphens only (Claude Code forbids `:` and other
characters in skill names). `<prefix>` comes from `config/assistant.yaml`.
"The assistant's skills" means `.claude/skills/<prefix>-*`. The role/function
split is declared in frontmatter `metadata`, never parsed from the name.

A role skill holds the general context of a function (who, what, where the
context lives) and an index of its function skills and of any pre-existing
skills it reuses. A function skill holds one procedure. Create a function skill
when the titular or a task will call it directly; otherwise keep the variant as
a file in the role skill's `references/`.

## Frontmatter contract

```yaml
---
name: exec-compliance-answer-questionnaire
description: >-
  Trigger-rich description in English: what it does, when to use it, what it
  does not cover. This is what routing matches on. See § Description.
model: sonnet            # haiku | sonnet | opus | fable
effort: medium           # low | medium | high | xhigh | max
metadata:
  kind: function         # system | role | function
  prefix: exec
  role: compliance
  function: answer-questionnaire   # omitted on role skills
  tier: standard         # light | standard | deep | design (see config/model-policy.yaml)
  context: ops/contexts/compliance.md
  storage:               # one entry per entity of data-schema.yaml
    form: {where: repo, path: data/exec/compliance/answer-questionnaire/form.jsonl}
    answer: {where: sheet, sheet_id: "<id>", tab: answers}
    documents: {where: drive, folder_id: "<id>"}
  dashboard: none        # none | <panel id from dashboard/panels.yaml>
  agent: none            # none | <agent name>: the skill is the process of agents/<name>/
  status: active         # active | paused | retired (shown in the skills projection)
  requires: [google-sheets]   # connectors/tools the skill needs
---
```

### Description

The description is loaded on every turn, by Claude Code and by Antigravity
(`docs/antigravity.md`), and tools show only its start. So:

- **At most 1024 characters** (hard limit of the Agent Skills standard; past
  it a tool may cut or refuse the skill). **Aim for 600.**
- **The first 200 characters say what the skill does and when to use it**,
  with the titular's own trigger phrases (they may be in the reply
  language, quoted). Do not open with the assistant's or the titular's name.
- **Then** the less common triggers and a short `Not for:` (skill names
  only). Longer boundaries go in the body (`## Not in scope`).

`scripts/sync-antigravity.py --skills [<SKILL.md>]` checks the length (error
over 1024, warning over 600); the `antigravity-sync.py` hook runs it after
each edit of a `SKILL.md`, and `--check` runs it over every skill.

`model` and `effort` are what main-assistant passes to the worker. System
skills use `kind: system`, no prefix/role, no storage unless they own data,
and **no `model`/`effort`**: they run inline, and those fields would switch
the caller's model.

## Body structure (role and function skills)

1. First line: `Run protocol: start with /open-run (role: <role>), end with /close-run.`
2. `## Scope` and `## Not in scope`, one or two sentences each.
3. `## Context`: which `ops/contexts/<role>.md` to read, which links matter.
4. `## Procedure`: the main case; variants in `references/`.
5. `## Data rules`: what is stored where (from `data-schema.yaml`), what stays
   link-only. Credentials and third-party documents are link-only, always;
   personal data follows `data.sensitive_policy` (`.claude/rules/data.md`).
6. `## What to log`: extra fields for the `summary` JSON, if any.
7. Role skills add `## Function skills` (index) and `## Reused skills`.
8. Optional `## Agent runs`: added by `manage-skill` when the skill belongs to
   an agent (`metadata.agent`). It says how the skill behaves when invoked
   with `agent=<name>`.

## data-schema.yaml

Every role and function skill that keeps data has a `data-schema.yaml` next to
its `SKILL.md`:

```yaml
entities:
  form:
    one_row_per: client security form
    fields:
      - {name: form_id, type: string, key: true}
      - {name: client, type: string}
      - {name: received_at, type: date}
      - {name: status, type: enum, values: [open, in_progress, sent]}
      - {name: document_link, type: url, sensitive: true}   # link-only
    retention: keep
    storage: {where: repo, path: data/exec/compliance/answer-questionnaire/form.jsonl}
  answer:
    one_row_per: question answered in a form
    fields:
      - {name: form_id, type: string}
      - {name: section, type: string}
      - {name: question, type: text}
      - {name: answer, type: text}
      - {name: evidence_link, type: url}
      - {name: reused_from, type: string}
    storage: {where: sheet, sheet_id: "<id>", tab: answers}
```

`open-run` reads it so the skill always writes the same shape; `manage-skill`
creates the files, headers or Sheet tabs from it.

## Who may change skills

Only `manage-skill`. It copies `templates/skills/{role,function}/`, asks the
intake questions, writes the files, creates storage from the schema, updates
`dashboard/panels.yaml` when asked, regenerates the `skills` projection, and
commits with `skill(<name>): ...`. A skill that discovers its own procedure is
wrong reports it at `close-run` as a proposal; it never edits itself.
