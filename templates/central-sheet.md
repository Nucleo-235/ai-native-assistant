# Central Sheet template

Create one Google Spreadsheet (suggested title: `<display_name> Central`) with
the seven tabs below, each with row 1 frozen and exactly these headers. The
schema is fixed: skills never add columns; extra fields go as short JSON at
the end of `summary`.

## Tab `log`

| ts | assistant | skill | task_id | trigger | model | effort | status | summary | link | pending_sync |
|---|---|---|---|---|---|---|---|---|---|---|

- `trigger`: chat | task | inbox
- `status`: ok | partial | error
- `pending_sync`: TRUE while the row exists only in the repo mirror

## Tab `decisions`

| date | skill | decision | rationale_link | status |
|---|---|---|---|---|

- `status`: active | revoked

## Tab `inbox`

| ts | source | request | target_skill | status | result_link |
|---|---|---|---|---|---|

- `source`: chat | dashboard | task
- `status`: open | in_progress | done | manual | candidate

## Tab `system`

| key | value |
|---|---|

Keys written by `setup-assistant`: `assistant_name`, `prefix`, `titular`,
`language`, `repo_url`, `dashboard_url`, `kit_version`, `storage_default`,
`model_policy_version`, `phase`.

## Tab `skills` (generated)

| name | kind | role | function | model | effort | storage | dashboard | last_run | status |
|---|---|---|---|---|---|---|---|---|---|

Written by `sync-mirror` from `.claude/skills/<prefix>-*` and `ops/log/`.
Never edit by hand.

## Tab `agents` (generated)

| name | skill | mode | trigger | runner | status | plan | last_run | runs_30d | ok_30d | review_open | flag |
|---|---|---|---|---|---|---|---|---|---|---|---|

- `mode`: ai | hybrid | deterministic
- `runner`: cloud | github-actions | launchd | manual | external
- `status`: draft | shadow | active | paused | retired
- `flag`: empty | failing | gate | promote:<step> | idle

Written by `sync-mirror` from `agents/*/agent.yaml` and `ops/log/` with
`project.py`. Never edit by hand.

## Tab `deliverables`

| deliverable_id | title | kind | skill | role | link | status | version | updated | related | last_task_id | confidential |
|---|---|---|---|---|---|---|---|---|---|---|---|

- `kind`: artifact | repo-doc | gdoc | gslides | gsheet | claude-doc | other
- `status`: proposed | confirmed | obsolete
- `confidential`: always FALSE here; confidential rows live only in
  `ops/deliverables.jsonl`

One row per key deliverable, upserted by `deliverable_id` by `close-run`
(`.claude/rules/data.md` § Deliverables rows). Feeds the dashboard's Key
deliverables block.

## Creating it with the connector

`setup-assistant` can create the spreadsheet through the Google Sheets or
Drive connector, add the tabs, write the header rows and freeze row 1. If the
connector cannot create spreadsheets, create an empty one by hand, paste its
id into `config/assistant.yaml`, and let `setup-assistant` add the tabs and
headers.
