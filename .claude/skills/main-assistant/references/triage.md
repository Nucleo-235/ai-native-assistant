# Triage (main-assistant step 2)

Goal: turn one message into a list of items, each owned by exactly one skill
or answered directly. Triage is read-only: Glob, Grep and Read only, plus the
one Bash call of § 5 (the automation signal).

## 1. Split into items

An item is one outcome the titular wants. Split when the message contains:

- several verbs with different objects ("fill the Acme form and renew the
  design-tool licence");
- a request plus a decision to record ("... and register that we chose X");
- a request plus a question ("... and how many forms are open?").

Do not split one procedure into its steps ("fill and send the form" is one
item). Keep the titular's own words for each item; they go verbatim into the
`request` field.

## 2. Collect candidates

1. Read `prefix` from `config/assistant.yaml`.
2. `Glob .claude/skills/<prefix>-*/SKILL.md`. For each file, Read only the
   frontmatter (first ~25 lines): `name`, `description`, `metadata.kind`,
   `metadata.role`, `metadata.function`.
3. System skills that own an item type directly (run inline, not delegated):

| Item type | Skill |
|---|---|
| record or revoke a decision | `/record-decision` |
| create or change a skill, role, procedure | `/manage-skill` |
| build, change, turn on, pause or retire an agent; automate a task on a trigger ("every Monday", "whenever X arrives") | `/manage-agent` |
| create, change, pause a recurring task or routine | `/manage-task` |
| process the inbox | `/process-inbox` |
| reconcile Sheet and `ops/`, republish the dashboard, push | `/sync-mirror` |
| first-run configuration | `/setup-assistant` |
| weekly summary, "what is waiting on me", "what happened this week", "o que está parado" | `/digest` |
| sync or check the Antigravity view, "prepara para usar o antigravity", before switching to Antigravity | `/sync-antigravity` |
| pull template changes, send an improvement to the template (needs a `!maintenance` turn) | `/sync-template` |

4. Skills installed outside the repo (user `~/.claude/skills/`, plugins): use
   the available-skills list the session already shows you. They are
   candidates only if a role skill's `## Reused skills` section indexes them;
   then delegate to that **role skill**, which calls the external skill. An
   external skill that fits but is not indexed: outcome `not_covered`, and
   `/manage-skill` indexes it in the matching role skill (no duplicate).

"Create an agent for X" with no trigger in sight still goes to
`/manage-agent`, which hands it to `/manage-skill` when there is no trigger.

## 2b. Deliverables lookup

When an item names a past output ("open the pricing deck", "where is the
vision doc", "update the roadmap diagram"), Grep `ops/deliverables.jsonl`
(case-insensitive) for the id, words of the title, or the link. The mirror
holds every registered deliverable, confidential ones included; the Sheet
tab does not. Prefer `confirmed` over `proposed`; skip `obsolete` rows unless
asked, and follow their `related` to the replacement.

- One hit, the item only asks to find or open it: outcome `question`; answer
  with title, link, status and version.
- One hit, the item asks to work on it: the row's `skill` is a strong
  candidate in § 3, and `deliverable: <id> <link>` goes into the worker's
  `context`.
- Several hits: list them (pure find) or pick the newest `updated` and note
  the assumption.
- No hit: match normally; the owning skill searches its own sources.

## 3. Match

For each item, pick the best candidate by description:

1. A function skill whose description names this procedure wins.
2. Else the role skill whose scope covers the area (one-off requests run in
   the role skill; R2).
3. Ties: prefer the narrower skill; if still tied, ask the titular once.
4. A description's "Not in scope" / "Do not use" clause excludes the skill.

## 4. Outcomes

| Outcome | When | Action |
|---|---|---|
| `covered` | a candidate matches | delegate (or run inline if system) |
| `not_covered` | no role skill covers the area, or the item is a repeatable procedure the titular or a task will call again and only a role skill exists, or an external skill must be indexed | `/manage-skill` inline with the item text, then delegate to the returned skill |
| `question` | answerable from loaded context with no further tool | answer in the report; no delegation |

A one-off request in a covered area is `covered` by the role skill; do not
create a function skill for it. If the worker later proposes one, it shows up
under `Needs you:`.

## 5. Automation signal

For each item:

1. Trigger words in the item's text ("every Monday", "whenever X arrives",
   "toda semana", "sempre que") give `trigger_hint` and confidence `trigger`.
2. ONE Bash call for all covered function skills of this request:
   `python3 .claude/skills/manage-agent/scripts/detect.py --skills <a,b>`.
   It prints one JSON line per candidate and nothing when there is none; it
   already excludes skills that have an agent or were answered `never`. The
   same call also prints review lines for running agents (`"kind":"review"`):
   keep them for step 4b.
3. Nothing else. Do not read the log yourself.

This is the only Bash call triage makes.

## 6. Output

Keep an internal list, e.g.:

```json
[
  {"text": "Fill the Acme security form", "outcome": "covered",
   "skill": "exec-compliance-answer-questionnaire", "depends_on": null,
   "automation": {"confidence": "trigger", "hint": "weekly-mon"}},
  {"text": "Register that we decided mandatory SSO", "outcome": "covered",
   "skill": "record-decision", "depends_on": null, "automation": null},
  {"text": "How many forms are open?", "outcome": "covered",
   "skill": "exec-compliance", "depends_on": null, "automation": null}
]
```

`depends_on` names another item whose result this one needs; such items run
after it, not in parallel. Note: "how many forms are open" needs a data read,
so it is `covered`, not `question`. Review lines are kept at request level,
not per item.
