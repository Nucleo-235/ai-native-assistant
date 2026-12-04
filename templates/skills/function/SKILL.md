---
name: {{prefix}}-{{role}}-{{function}}
description: >-
  <!-- Trigger-rich, English, 3-6 sentences. The one procedure this skill
  performs for {{display_name}}'s titular, its inputs and output, and the
  phrasings that should trigger it (any language, even without naming the
  skill). End with "Not for: ..." (other procedures of the same role, one-off
  requests that belong to /{{prefix}}-{{role}}). -->
model: {{model}}
effort: {{effort}}
metadata:
  kind: function
  prefix: {{prefix}}
  role: {{role}}
  function: {{function}}
  tier: {{tier}}
  context: ops/contexts/{{role}}.md
  storage: {}            # one entry per entity of data-schema.yaml; {} when none
  dashboard: none        # none | <panel id from dashboard/panels.yaml>
  requires: []           # connectors/tools, e.g. [google-sheets, google-drive]
---
Run protocol: start with /open-run (role: {{role}}), end with /close-run.

# {{prefix}}-{{role}}-{{function}}

## Scope

<!-- One or two sentences: exactly which procedure, triggered how
     (chat, task, inbox), producing what. -->

## Not in scope

<!-- One or two sentences: what looks similar but belongs elsewhere. -->

## Context

- Read `ops/contexts/{{role}}.md` and `ops/contexts/core.md`.
<!-- Links this procedure needs (templates, folders, source systems).
     Links only. -->

## Procedure

<!-- Numbered steps for the main case, concrete: which connector tool, which
     file, which field. Include:
     - inputs to check first (missing input in chat: NEEDS_INPUT; in a task:
       park in inbox as manual);
     - where to read prior data (e.g. reuse earlier answers from the answer
       entity before drafting new ones);
     - the irreversible/external step, gated: proceed only if the request
       carries "Approved by titular (<ts>): ..."; otherwise NEEDS_INPUT (chat)
       or inbox status=manual with a ready prompt (task);
     - what to write, per data-schema.yaml, before /close-run.
     Variants: references/<variant>.md. -->

1. <!-- step -->

## Data rules

<!-- Each entity from data-schema.yaml with its location and when a row is
     written or updated (key field). Link-only fields named explicitly.
     Personal data, credentials and third-party documents are link-only. -->

## What to log

<!-- Extra keys for the close-run summary JSON, e.g.
     {"form_id": "...", "answers": 42, "reused": 30}. No personal data. -->
