# Install the agent {{name}} ({{external_system}})

## What this is

`{{name}}` runs inside {{external_system}}, not in this repository. The
assistant keeps the source and these steps; you install it. It never sends,
shares or deletes anything on its own: what needs your OK becomes a draft or an
inbox row for `/{{skill}}`.

## Before you start

- Access needed: TODO (builder): the account and permissions needed in {{external_system}}.
- No credentials in the repository. Anything secret goes into the system's own
  settings (for Apps Script: Project Settings, Script Properties).
- You need the id of the central Sheet (`sheets.spreadsheet_id` in `config/assistant.yaml`).

## Install

1. TODO (builder): create the project or flow in {{external_system}} and where it is bound.
2. TODO (builder): paste `agents/{{name}}/external/Code.gs` (or the files listed here) into it.
3. TODO (builder): set the properties or settings (`CENTRAL_SHEET_ID`, `ASSISTANT_NAME`, others).
4. TODO (builder): authorize the permissions it asks for and check each one is needed.
5. TODO (builder): run the function that installs the trigger, with the cadence you want.

## Test it

Run it once by hand: TODO (builder): the function or button to run. Expect:
nothing new means no log row; new work means exactly one row in the Sheet `log`
tab (trigger `task`, model `none`, summary ending in `{"agent":"{{name}}","items":<n>}`)
and, for anything that needs approval, a draft or an inbox row with status `manual`.

## Tell the assistant

Say: "agent {{name}} is installed, <link>". The assistant records the link and
sets the status; turning the trigger on for real is a separate request from you.

## Pause or remove

Pause: TODO (builder): how to disable the trigger. Remove: delete the trigger,
then the project or flow, then tell the assistant so it can retire the agent.
