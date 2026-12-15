# Plan format (`agents/<name>/plan.md`)

Written by the `agent-planner` subagent, read by the `agent-builder`
subagent and, later, by whoever wonders why the agent is built this way.
English. No secrets, no personal data. Keep it under ~150 lines: tables and
short lines, no essays.

```markdown
# Plan: <agent name>

brief: <trigger, process, output, volume, in two or three lines>
planned: <YYYY-MM-DD>   chosen: <A|B|C|none yet>

## Plan A: AI-full
mode: ai   runner: <runner>   trigger: <type + cron or event>
(a header line may read `runner: external (<system>)`)

| # | Step | Kind | Does | Uses |
|---|---|---|---|---|
| 1 | collect | ai | ... | <connector or tool> |

- credentials: <names and where they live, or "none (account connectors)">
- cost per run: <none|low|medium|high> (<what drives it>); runs per month: <n>
- build effort: <S|M|L> (<what has to be written>)
- quality: baseline
- fails when: <mode> -> <how it shows up>
- review load: <what lands in front of the titular, how often>

## Plan B: deterministic-first
mode: <hybrid|deterministic>   runner: ...   trigger: ...

(same table; every `ai` row carries "why a script cannot do this" in Does)

- credentials: ...
- cost per run: ...
- build effort: ...
- quality vs A: <same|better|worse>, <because, and how the gap is closed>
- fails when: ...
- review load: ...

## Plan C: <native feature>      (only when one really does the job)

## Recommendation
<A|B|C>: <one or two lines: the deciding trade-off>

## Skill intake
skill: <existing skill name | new: <prefix>-<role>-<function>>
tier: <light|standard|deep|design>   model/effort: <model>/<effort>
entities: <entity: fields, storage> (or "none")
dashboard: <none | panel proposal>
changes to an existing skill: <none | what to add>

## Task
(runner external: `none (runner external): system <name>, logs <sheet|none>`)
name: <task name>   runner: <runner>   schedule: "<cron>" (<plain reading>)
trigger: <schedule|poll|event>   event: <"" | the event name, as in .claude/rules/tasks.md>
exec: <skill|script>   script: <path or "">   args: "agent=<name>"
env: <names of the secrets the script reads, or []>
allowed_tools: <only what the run needs>

## Build spec (plan <letter>)
Files, in the order to write them. Each entry says what the file does, its
inputs and outputs, and the checks that prove it works.

1. `agents/<name>/scripts/run.py`: ...
   - reads: ...   writes: ...
   - `--dry-run` prints: ...
2. ...

Acceptance: <the dry-run output that means the agent works>
```

For `runner: external` the build spec lists `agents/<name>/external/INSTALL.md`
and the source files, and its Acceptance is a manual test the titular can run
in the other system.

Rules for the planner:

- The two plans must differ in what runs, not in wording. If every step
  truly needs judgment, B is a deterministic gate and collection in front of
  a smaller model, and the plan says so.
- "Deterministic" never wins by making the result worse. If B is worse on
  quality, say it and say what would close the gap.
- Cost classes: `none` no model; `low` one light-tier call; `medium` a
  standard-tier run; `high` a deep-tier run or many calls.
- Name every credential a script needs. Scripts cannot use the account's
  connectors.
- Plan C always uses `runner: external`. B may use it when the system offers
  a deterministic runtime with native access; say what the titular must
  install by hand.
- When re-planning with `evidence`, start from the current agent
  (`agent.yaml`, `plan.md`) and say what changes.
- Write the build spec only for the recommended plan, precise enough that a
  standard-tier builder writes the files without design decisions left.
