---
name: digest
description: >-
  Weekly summary of the assistant's work for the titular, built by a script
  from the ops/ mirror (log, inbox, decisions, deliverables): what was
  delivered, what waits on the titular, what is stuck, what was decided and
  which key deliverables changed. Use when the titular asks "resumo da
  semana", "what happened this week", "o que está parado", "what is waiting
  on me", "status geral", or as a recurring task (`/digest`). Writes
  ops/digests/<YYYY>-W<ww>.md. Read-only towards everything else: it never
  sends or posts the summary (that would be an approval action of another
  skill).
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  requires: []
---

# digest

Runs inline (main-assistant routes "weekly summary" requests here, a task
runs `/digest` directly). Run protocol: start with `/open-run` (skill
`digest`), end with `/close-run`.

## Inputs

| Input | Default |
|---|---|
| `days` | `7` |
| `until` | today (UTC) |

## Procedure

1. **Build.** Run
   `python3 .claude/skills/digest/scripts/digest.py --days <days> --until <YYYY-MM-DD> --out ops/digests/<YYYY>-W<ww>.md`
   (ISO week of `until`). It prints counts as JSON. No model work goes into
   building it: every line comes from the mirror. Run `/sync-mirror` first
   only when the titular asks for Sheet-side changes to be included.
2. **Read the file** and answer the titular in `assistant.language`, at most
   eight lines: the numbers line, then **Waiting on you** (all of it), then
   the two or three most important items of **Stuck**, **Delivered** and
   **Decided**. Link the file. Do not re-run skills or open their outputs to
   enrich the summary.
3. **Close** with `/close-run`: `status=ok`, summary
   `Weekly summary <from>..<to>: <n> requests, <w> waiting on the titular, <s> stuck.`,
   `link` = the digest path, `next` = the first item waiting on the titular
   (`you=true`) or empty. In a task run, `trigger=task`.

## Data rules

- The digest repeats only what the mirror holds: outcomes, links, ids. No
  personal data beyond what the log may carry (`.claude/rules/data.md`
  § Sensitive data); confidential deliverables show their id only.
- `ops/digests/` is mirror-side output: committed by the owner's close-run,
  never sent to the Sheet.

## What to log

`{"requests":<n>,"waiting":<w>,"stuck":<s>}` in the summary tail.
