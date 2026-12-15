---
name: manage-agent
description: >-
  Creates, updates, lists, activates, pauses or retires this assistant's
  agents (agents/<name>/): a skill that runs on a trigger without the titular
  starting it. Use when the titular says "automate X", "create an agent for
  Y", "run this whenever Z arrives", "toda segunda faz W sozinho", "cria um
  agente", "automatiza isso", accepts main-assistant's offer to build an
  agent for a repeating task, or wants to turn an agent on, pause it, change
  its trigger or see what agents exist. Plans at least two alternatives (AI-
  full and deterministic-first) with a higher model, lets the titular pick,
  then builds with a cheaper one. The ONLY skill allowed to write under
  agents/. Not for a skill with no trigger (manage-skill), a plain schedule
  for an existing skill with nothing to design (manage-task), or running the
  work itself.
metadata:
  kind: system
  requires: []
---

# manage-agent

Runs inline (it asks the titular questions). Contract:
`.claude/rules/agents.md`; read it before the first step. This file is the
sequence only. It never writes `.claude/skills/` or `tasks/` itself: it
calls `/manage-skill` and `/manage-task` inline, pre-answered. Thinking is
delegated: `agent-planner` designs, `agent-builder` builds, scripts do the
rest.

Inputs: `request` (the titular's words or main-assistant's item), optional
`skill` (the process), `trigger_hint` (from `detect.py` or the request),
`parent_task_id`.

Pick the branch from the request and follow only that one:

| Request | Branch |
|---|---|
| build an agent, automate, accepted offer | Create |
| turn on, shadow, activate, pause, retire, change schedule or output | Update |
| change the trigger type or the mode | Update, then re-plan (Create steps 4-9) |
| what agents exist, status | List |

Every branch opens with `/open-run` (`skill=manage-agent`,
`task_id=manage-agent-<YYYYMMDD>-<HHMM>-<slug>`, or the `task_id`
main-assistant passed) and ends with `/close-run`.

## Create

1. **Unattended?** (`trigger=task`, `attended=false`, headless): do not
   build. Write an inbox row `status=candidate`, `target_skill=manage-agent`,
   `request` = the text plus the trigger hint; close `partial`; stop.
2. **Resolve.** Name (`.claude/rules/agents.md` § Layout). If
   `agents/<name>/agent.yaml` exists or another agent already uses the same
   skill and trigger, this is an Update. If there is no trigger and none can
   be found, say so and hand the request to `/manage-skill`: it is a skill.
3. **Intake**, ONE `AskUserQuestion`, in the titular's `language`, only the
   questions still open (payload in `references/intake.md`): trigger,
   standard process, where the output lands for review, volume. Everything
   already known from the request, the skill and `trigger_hint`: do not ask.
   Nothing open: skip the call.
4. **Plan.** Read `agents.plan` in `config/model-policy.yaml` (tier ->
   `model`, `effort`). Call the `Agent` tool, `subagent_type: agent-planner`,
   that model and effort, foreground, prompt:

   ```
   Plan an agent.
   agent: <name>
   skill: <existing skill name | new: <one line>>
   trigger: <type and detail>
   process: <skill path | the steps the titular described | free>
   output: <where results land; who reviews>
   volume: <runs per month, items per run, or "unknown">
   environment: runners=<in use or possible>; connectors=<names>; credentials=<names already available, or "none">
   context: <ops/contexts/<role>.md, links>
   write_to: agents/<name>/plan.md
   ```

   `NOT_AN_AGENT`: report it and stop (close `ok`). Do not read `plan.md`
   back; work from the `PLAN:` block.
5. **Choice**, ONE `AskUserQuestion`: one option per plan, the recommended
   one first with "(Recommended)", each label and description built from
   the `PLAN:` line (mode, cost per run, build effort, credentials, review
   load), plus `Not now`. Say in the question that the pick also approves
   the skill settings in the plan. `Not now`: keep `plan.md`, go to step 9
   with subject `agent(<name>): plan`, and stop there.
   A pick other than `recommend`: continue the same planner (`SendMessage`)
   with `add build spec for plan <letter>` before step 7.
6. **Skill.** When the plan's `## Skill intake` names a new skill or changes
   to an existing one: `/manage-skill` inline with `agent=<name>`,
   `intake=pre-approved`, `plan=agents/<name>/plan.md`, `commit=parent`. It
   asks nothing and does not commit.
7. **Build.** Read `agents.build` in `config/model-policy.yaml`. Call
   `Agent`, `subagent_type: agent-builder`, that model and effort,
   foreground, prompt:

   ```
   Build the agent <name> from agents/<name>/plan.md, plan <letter>.
   scaffold: python3 .claude/skills/manage-agent/scripts/scaffold.py --name <name> --skill <skill> --mode <mode> --trigger-type <type> --schedule "<cron>" --source "<source>" --runner <runner> --task <task|null> --lands-in "<where>" --review-load "<text>" --chosen-plan <letter> --description "<one line>"
   ```

   `SPEC_GAP`: continue the planner with the gap, then the builder again
   (once). `BUILT` with `dry_run` not ok after that: keep the files, close
   `partial`, report what failed.
8. **Task** (not for `trigger.type: manual`): `/manage-task` inline with
   `agent=<name>`, the values of the plan's `## Task` section,
   `enabled=false`, `commit=parent`. It asks nothing, loads no runner and
   does not commit.
9. **Validate and commit.**
   `python3 .claude/skills/manage-agent/scripts/validate.py <name>` must
   pass. Record the answer:
   `python3 .claude/skills/manage-agent/scripts/detect.py --mark <skill> built`
   (`later` after `Not now`). Stage `agents/<name>/`, the skill folder(s)
   and `tasks/<task>.yaml` touched in steps 6 and 8, and new `data/`
   folders. Subject `agent(<name>): create <mode>, <trigger> -> /<skill>`.
   Commit path: the same as `manage-skill` step 12 (`git.structural_changes`:
   `pr` = branch `agent/<name>` from the latest ops branch, push, pull
   request; `direct` = current branch).
10. **Close.** `/close-run`, summary e.g.
    `Built weekly-ai-digest (hybrid, schedule). {"agent":"weekly-ai-digest","plan":"B","mode":"hybrid","skill":"exec-ai-digest","task":"weekly-ai-digest","status":"draft"}`.
    Return: the agent name, status `draft`, the dry-run result, what the
    titular must add (credentials, the pull request) and the sentence that
    turns it on ("turn on <name> in shadow").

## Update

Read `agents/<name>/agent.yaml`; change only what was asked.

- **Status.** `shadow` or `active`: set `status`, then `/manage-task`
  `agent=<name>` `enabled=true` (it renders and loads the runner, or prints
  the cloud instructions). `paused`: set `status`, `/manage-task` disable.
  `retired`: confirm once, then disable and set `status` (files stay).
  `active` is allowed only from `shadow`.
- **Schedule, args, output, review destination.** Edit `agent.yaml` and, for
  the schedule, `/manage-task` update. No planner.
- **Trigger type or mode.** Re-plan: Create steps 4 to 9, subject
  `agent(<name>): update ...`.

Validate, commit `agent(<name>): update <what>`, `/close-run`.

## List

`python3 .claude/skills/manage-agent/scripts/validate.py --list` prints the
table (name, skill, mode, trigger, runner, status, last run). Reply with it.
It changes nothing; it still opens and closes the run.

## What to log

`skill=manage-agent`, summary as in Create step 10 with
`"action":"create|plan|update|list"`.

References: `references/intake.md` (the intake payload),
`references/plan-format.md` (what the planner writes).
