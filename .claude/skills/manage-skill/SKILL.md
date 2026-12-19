---
name: manage-skill
description: >-
  Creates or updates this assistant's role and function skills
  (.claude/skills/<prefix>-*): new area of work, new repeatable procedure,
  change to how a skill works, its model/effort, data model, storage or
  dashboard panel, or indexing a skill installed outside the repo. Use when
  main-assistant finds no skill for a request, when the titular says "create
  a skill/assistant for X", "from now on do Y this way", "change how Z
  works", "stop storing W", "add a panel for V", or when a worker proposal is
  accepted. The ONLY skill allowed to write under .claude/skills/. Not for
  agents with a trigger (manage-agent), recurring schedules (manage-task) or
  running the work itself.
metadata:
  kind: system
  requires: [google-sheets, google-drive]
---

# manage-skill

Runs inline (it asks the titular questions). It is the only writer of
`.claude/skills/`. It never edits system skills (`kind: system`), rules,
hooks or templates: those are boilerplate maintenance (`!maintenance` or
`ASSISTANT_GUARD=off`).

Inputs: `request` (item text from main-assistant, the titular's message, or
an accepted worker proposal) and optional `parent_task_id`. Optional, all sent
by `/manage-agent`: `agent=<name>`, `intake=pre-approved` with `plan=<path>`,
`commit=parent`.

## Procedure

### 1. Open the run

`task_id = manage-skill-<YYYYMMDD>-<HHMM>-<slug>`; invoke `/open-run` with
`skill=manage-skill`, that `task_id`, `trigger=chat` (or `task`/`inbox` as
given). Read `config/assistant.yaml` (`prefix`, `language`, `storage.default`,
`git.structural_changes`, `drive.*`) and `config/model-policy.yaml`.

### 2. Parse and classify

1. Extract: the area of work (role), the procedure (if any), inputs, outputs,
   systems touched, what is irreversible or external, what data is produced.
2. Role vs function (`.claude/rules/skills.md`): a **function** skill when the
   titular or a task will call that procedure directly; otherwise the variant
   is a file in the role skill's `references/`. A function skill always needs
   its role skill; create the role first if missing.
3. Names: follow `references/naming.md`.

### 3. Check what exists

1. `Glob .claude/skills/<prefix>-*/SKILL.md`; read frontmatter of each.
2. Same role exists: **extend** it (new reference, new function skill, index
   entry) instead of creating a parallel role.
3. Same procedure exists: **update** it; go to "Update mode" below.
4. A skill installed outside the repo (user or plugin, from the session's
   available-skills list) already does the procedure: do not duplicate it.
   Add it to the role skill's `## Reused skills` with when to call it, and
   stop after step 9 (no new function skill, usually no data).

### 4. Draft

1. Copy `templates/skills/role/` or `templates/skills/function/` to
   `.claude/skills/<name>/` (SKILL.md and data-schema.yaml).
2. Replace `{{prefix}}`, `{{role}}`, `{{function}}`, `{{display_name}}`; keep
   `{{model}}`, `{{effort}}`, `{{tier}}` until intake answers.
3. Write the body: description (trigger-rich, English, with a short "Not
   for" clause; at most 1024 characters, aim for 600, what and when in the
   first 200: `.claude/rules/skills.md` § Description), Scope, Not in scope, Context, Procedure, Data rules, What to log.
   Remove the HTML guidance comments. Long variants go to `references/*.md`.
4. Propose the data model: entities, `one_row_per`, fields with types,
   `sensitive` flags, retention (see `references/data-schema.md`).

### 5. Intake (one AskUserQuestion call)

With `intake=pre-approved`: read only the `## Skill intake` section of the
plan file, apply it as the four answers, do not call `AskUserQuestion`.

Otherwise ask exactly the four questions of `references/intake.md` in one call, in the
titular's `language`: (a) model/effort, (b) data model, (c) storage per
entity, (d) dashboard. Apply the answers; if (b) changed the entity set, ask
the follow-up storage question the reference describes.

### 6. Write

1. `SKILL.md`: frontmatter `model`, `effort`, `metadata.tier`,
   `metadata.storage` (one entry per entity), `metadata.dashboard`,
   `metadata.requires`, `metadata.context: ops/contexts/<role>.md`.
2. `data-schema.yaml`: the agreed entities with their `storage`. No data
   kept: `entities: {}`; `metadata.storage: {}`.
3. `references/*.md` as drafted.
4. Function skill: add a line to the role skill's `## Function skills`:
   `- /<name>: <one-line when to use>`.
5. With `agent=<name>`: set `metadata.agent: <name>` and append this section:

```
## Agent runs

Invoked with `agent=<name>`: read `agents/<name>/agent.yaml` first. Follow its
`status` (`shadow`: every output goes to `output.lands_in` for review, and
nothing is written outside `ops/`, `data/` and the central Sheet) and its
`steps` (run each `kind: script` step with the agent's scripts; do the
`kind: ai` steps yourself). Unattended: approval-level actions become inbox
rows with `status=manual`. End the log `summary` with
`{"agent":"<name>","items":<n handled>,"judgment":[<ids of the ai steps where judgment changed the output>]}`.
```

### 7. Create storage

Per entity, per `references/data-schema.md` "Creating storage": `repo` (mkdir,
csv header or empty jsonl), `sheet` (own spreadsheet, one tab per entity,
header row), `drive` (folder under `drive.root_folder_id`), `both`, `none`.
Write the resulting ids back into `metadata.storage` and `data-schema.yaml`;
for Drive also set `drive.roles.<role>: <folder_id>` in
`config/assistant.yaml`. A connector that is missing or fails: keep the
entity as `repo` for now, and list "create <entity> on <sheet|drive>" under
`Needs you:`.

### 8. Context file

If `ops/contexts/<role>.md` does not exist, create it from
`templates/skills/context.md` (sections: `updated:` header, Facts, Rules,
Open items, Learnings). Fill Facts and Rules only from what the titular said.

### 9. Dashboard

If (d) is yes, append one entry per panel to `dashboard/panels.yaml` (create
the file with `panels:` if missing). Keys and values are documented in the
header of `dashboard/panels.yaml`; follow its design rule: a skill block is
**at a glance, then the detail**. Every block has at least one glance panel
(`count_by:<field>` on a status, owner or project field, or `latest`) and one
`list` panel with each row's source, all sharing one `section` (only the
`list` when the titular chose "list only"):

```yaml
  - id: <name>-<entity>-by-status
    skill: <name>
    section: <block heading in English, e.g. Security forms>
    title: <Entity> by status
    source: entity:<entity>    # log | entity:<name> | sheet:<tab>
    aggregation: count_by:status
    order: <next integer>
  - id: <name>-<entity>-latest
    skill: <name>
    section: <same block heading>
    title: Latest <entities>
    source: entity:<entity>
    fields: [<id>, <title>, status, updated_at]   # what a row shows; the phone view stacks them
    aggregation: list
    links: [<url fields, e.g. source_link>]        # shown as icons in the row's Source cell
    task_field: last_task_id                        # when the entity keeps the run that last touched it
    order: <next integer>
```

To make rows traceable, the entity should carry a `*_link` field for its
source and, when runs update it, a `last_task_id` field (propose both in the
data-schema intake when the panel is wanted). Keep `fields` to 4-8 short
columns: on phones each row becomes a card of label/value lines.

Set `metadata.dashboard` to the panel id (first panel if several). Note in the
result that `/sync-mirror` must republish the dashboard.

### 10. Validate (all must pass before committing)

- [ ] Name matches `^<prefix>-[a-z0-9]+(-[a-z0-9]+)*$`, folder name == `name`.
- [ ] `python3 scripts/sync-antigravity.py --skills .claude/skills/<name>/SKILL.md`
      reports no `ERROR` (description at most 1024 characters); a `warn` over
      600 is shortened unless the titular asked to keep it.
- [ ] Frontmatter has `name`, `description`, `model` (haiku|sonnet|opus|fable),
      `effort` (low|medium|high|xhigh|max), `metadata.kind` (role|function),
      `prefix`, `role`, `function` (function skills only), `tier`, `context`,
      `storage`, `dashboard`, `requires`; `metadata.agent` is optional (`none` or
      an existing `agents/<name>/`).
- [ ] First body line is exactly
      `Run protocol: start with /open-run (role: <role>), end with /close-run.`
- [ ] Every entity in `data-schema.yaml` has a matching key in
      `metadata.storage` with the same `where`/path/ids, and vice versa.
- [ ] Every `sensitive: true` field is a `url` (link-only).
- [ ] No `{{` placeholders and no `<!--` comments left.
- [ ] No personal data, credentials or client documents in examples (use
      `Acme`, `<link>`, `<id>`).
- [ ] `metadata.dashboard` id exists in `dashboard/panels.yaml` (or `none`).
- [ ] SKILL.md under ~180 lines.

### 11. Projection

Invoke `/sync-mirror` with `step=projection` so the `skills` tab and
`ops/skills.yaml` include the new or changed skill. If it cannot run now, say
so in the summary (`"projection":"pending"`).

### 12. Commit

With `commit=parent`: skip; the caller commits the skill with the agent.

Stage `.claude/skills/<name>/` (and the role skill if touched),
`ops/contexts/<role>.md`, `dashboard/panels.yaml`, `config/assistant.yaml` if
changed, and new `data/` folders. Subject:
`skill(<name>): create <one line>` or `skill(<name>): update <one line>`.

- `git.structural_changes: direct`: commit on the current branch; push it if
  `git.auto_push` is true.
- `git.structural_changes: pr` (default): the skill change ships first, in
  its own skill-only PR, before any ops/run commit that uses it. Always
  branch from the latest main, never from the current branch, also in a
  cloud session that works on its own branch: `git fetch origin main`,
  `git worktree add -b skill/<name> <tmp> origin/main` (or
  `git switch -c skill/<name> origin/main` with a clean tree), write or copy
  only the skill files listed above, commit, `git push -u origin
  skill/<name>`, open the PR (title = the commit subject; body ends with the
  attribution line the session requires), then return to the original
  branch. Never mix skill changes with `ops:` commits in one branch or PR.
  The current session may still use the new skill from the working tree;
  report the PR link under `Needs you:` (merge makes it official for task
  runs and other sessions).

### 13. Close

Invoke `/close-run` with `task_id`, `status`, summary e.g.
`Created exec-compliance-answer-questionnaire. {"skills":["exec-compliance","exec-compliance-answer-questionnaire"],"entities":{"form":"repo","answer":"sheet"},"dashboard":"exec-compliance-answer-questionnaire-by-status"}`.
No separate commit of the log line here: main-assistant's `close-run` commits
`ops/`. Return to the caller: the skill name(s) to delegate to, and anything
for `Needs you:`.

## Update mode

1. Read the current SKILL.md, data-schema.yaml, references.
2. Apply the requested change; keep everything else.
3. Re-ask only the intake questions the change affects: new procedure or
   different risk -> (a); new or changed data -> (b) and (c); new data or the
   titular mentions the dashboard -> (d). Nothing affected: no question.
4. Data model changes never delete stored data: new fields are appended
   (csv header gets the new column at the end; existing rows stay), removed
   fields are marked `deprecated: true` in the schema.
5. Steps 7-13 as above, with `update` in the commit subject.

References: `references/intake.md` (AskUserQuestion payload, applying
answers), `references/naming.md` (names, examples, collisions),
`references/data-schema.md` (entities, field types, storage creation).
