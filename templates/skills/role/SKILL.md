---
name: {{prefix}}-{{role}}
description: >-
  <!-- Trigger-rich, English, 3-6 sentences. What area this role covers for
  {{display_name}}'s titular, the kinds of requests it owns (list verbs and
  objects the titular actually uses, in any language), and that it runs one-off
  requests in this area when no function skill fits. End with "Not for: ..."
  naming neighbouring roles. Routing matches on this text only. -->
model: {{model}}
effort: {{effort}}
metadata:
  kind: role
  prefix: {{prefix}}
  role: {{role}}
  tier: {{tier}}
  context: ops/contexts/{{role}}.md
  storage: {}            # one entry per entity of data-schema.yaml; {} when none
  dashboard: none        # none | <panel id from dashboard/panels.yaml>
  requires: []           # connectors/tools, e.g. [google-sheets, google-drive, slack]
---
Run protocol: start with /open-run (role: {{role}}), end with /close-run.

# {{prefix}}-{{role}}

## Scope

<!-- One or two sentences: the area of work, for whom, with which systems. -->

## Not in scope

<!-- One or two sentences: neighbouring areas and which skill owns them. -->

## Context

- Read `ops/contexts/{{role}}.md` (Facts, Rules, Open items, Learnings) and
  `ops/contexts/core.md`.
<!-- List the links that matter: systems, folders, dashboards, policies.
     Links only; never copy documents or personal data here. -->

## Procedure

<!-- The general way this role handles a one-off request, as numbered steps:
     1. Pick a function skill from the index below; if one fits, return
        RE-DELEGATE: <function skill> (when running as a worker).
     2. Otherwise do the request here, step by step.
     3. Irreversible or external action without an approval line in the
        request: prepare it, finish the rest, and list it in pending_approvals
        (chat), or park it in inbox as manual (task). See
        .claude/rules/autonomy.md.
     4. If the same kind of request keeps coming, add a proposal at
        /close-run: "create function skill <name>".
     Variants go to references/<variant>.md, one file each. -->

## Data rules

<!-- From data-schema.yaml: each entity, where it lives (repo path, sheet tab,
     drive folder) and the write order (skill data, then decision, then the log
     line). State explicitly which fields are link-only (sensitive: true).
     Personal data, credentials and third-party documents are link-only, always.
     No entities: "This role keeps no data of its own; the run log is enough." -->

## What to log

<!-- Extra keys for the JSON at the end of the close-run summary, e.g.
     {"items": 3, "function": "none"}. Keep it short; no personal data. -->

## Function skills

<!-- Index, one line each: - /{{prefix}}-{{role}}-<function>: when to use it.
     manage-skill appends here when it creates a function skill. -->

- none yet

## Reused skills

<!-- Skills installed outside this repo (user or plugin) that this role calls
     instead of duplicating: - /<skill>: when to call it, what to pass. -->

- none
