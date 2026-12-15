# Intake (manage-agent Create steps 3 and 5)

Step 3 is ONE `AskUserQuestion` call with only the questions still open, in the
titular's `language` (examples in English). At most 4 questions per call, 2-4
options each, and a free-text "Other" is always added: use it for edits. Put
the full proposal in the question text. Nothing open: no call.

## Trigger (header `Trigger`)

Options come from `.claude/rules/agents.md` § Triggers. Propose the likeliest
first with "(Recommended)", then the nearest others (2-4 total).

```json
{"header": "Trigger", "question": "When should exec-ai-digest run on its own? Proposed: every Monday at 08:00 (cron 0 8 * * 1, local time).", "multiSelect": false,
 "options": [
  {"label": "Schedule: Mondays 08:00 (Recommended)", "description": "Cron, runs even when nothing changed"},
  {"label": "Poll: check for new items hourly", "description": "A script checks a watermark and calls the skill only when there is work"},
  {"label": "Event: when something happens", "description": "A GitHub event or an external call; name it in Other"},
  {"label": "Manual only", "description": "No trigger: it stays a skill"}]}
```

Rules: schedule gives the cron in plain words; poll names what is checked
(mail label, Sheet, channel); event names the event; `manual` goes last and
means "this is a skill" (hand over to `/manage-skill`). Skip when the request
or `trigger_hint` states the trigger. The runner is the planner's call: it
may propose `external` (another system) and the plan choice shows it.

## Process (header `Process`)

```json
{"header": "Process", "question": "Which process should the agent run?", "multiSelect": false,
 "options": [
  {"label": "Existing: exec-ai-digest (Recommended)", "description": "Function skill that already holds the procedure"},
  {"label": "Define a new skill now", "description": "manage-skill creates it, pre-approved by the plan"},
  {"label": "Free: no fixed procedure", "description": "The planner proposes the steps"}]}
```

Rules: the 1-2 function skills that match by description, then "Define a new
skill now", then "Free". Skip when a function skill already holds the
procedure (named in the request, or `skill` was passed).

## Output (header `Output`)

```json
{"header": "Output", "question": "Where should results land for your review? Proposed: inbox (one row per run, status open).", "multiSelect": false,
 "options": [
  {"label": "Inbox (Recommended)", "description": "One row per run; you review in the dashboard or in chat"},
  {"label": "A file under data/", "description": "data/agents/<name>/..., reviewed when you want"},
  {"label": "A draft in Drive or a Sheet", "description": "Name it in Other; nothing is sent to others"}]}
```

Rules: inbox first unless the skill already writes elsewhere; nothing is sent
to third parties from an unattended run (R4). Skip when the skill's
`data-schema.yaml` or the request fixes the destination.

## Volume (header `Volume`)

```json
{"header": "Volume", "question": "Roughly how much work per run? It decides whether a script pays off.", "multiSelect": false,
 "options": [
  {"label": "A few items a month", "description": "Low volume: AI-full is usually fine"},
  {"label": "A few items a week", "description": "Medium"},
  {"label": "Dozens per run or daily", "description": "High: deterministic steps save tokens"},
  {"label": "Unknown", "description": "The planner assumes low and says so"}]}
```

Skip when `detect.py` or the request already gives it.

## Applying answers

Trigger -> trigger type, cron, source; Process -> `skill` (new: step 6);
Output -> `output.lands_in`; Volume -> the planner's `volume` (step 4).

## Plan choice (Create step 5)

One question, header `Plan`, one option per plan in the `PLAN:` block plus
`Not now` last (2-4 options in all, so at most three plans).

```json
{"header": "Plan", "question": "Which plan should I build? The pick also approves the skill settings in the plan (model, data, storage, dashboard).\nA: AI-full, low cost per run, S effort. B: hybrid, none until there is work, M effort, needs MAIL_TOKEN.", "multiSelect": false,
 "options": [
  {"label": "B: deterministic-first (Recommended)", "description": "hybrid; cost none when idle; build M; credential MAIL_TOKEN; you review 1 inbox row a week"},
  {"label": "A: AI-full", "description": "ai; cost low per run; build S; no credentials; you review the same row"},
  {"label": "Not now", "description": "Keep the plan, build nothing"}]}
```

Rules: label = `<letter>: <plan name>`; the plan named by the `recommend:`
line of `PLAN:` goes first with "(Recommended)". Description = that plan's
`PLAN:` line (mode, cost, effort, credentials, review load) in one line.
`C: none` is left out. `Not now` always last.
