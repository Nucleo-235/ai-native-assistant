# Dashboard

`index.html` is the source of the assistant's dashboard, published as a Claude
artifact (a private page on claude.ai that the titular can share). It is one
self-contained HTML file: no build, no external fonts, scripts or CDNs.
`panels.yaml` declares extra panels (see its header).

The page reads the six central tabs (`log`, `decisions`, `inbox`, `system`,
`skills`, `agents`) through one interface, `adapter.loadTabs([...])`, with two adapters:

| `data_source` | Adapter | Capability the page needs |
|---|---|---|
| `sheet` (default) | Reads each tab with the viewer's Google Sheets connector (`get_values`, range `<tab>!A:Z`, row 1 = headers); the inbox form appends with `append_values`; the item popup changes an inbox row's status with `update_values` | `mcp` |
| `db` | Reads artifact DB collections of the same names, one document per row; the inbox form adds a document to `inbox` | `db` and `user` |

If the capability is missing, the page shows a banner and whatever loaded.

## Layout: at a glance, then the detail

Every section answers two questions in this order: **what is the state now**
(tiles, bar charts, a 14-30 day run chart) and **which rows make it up** (the
list, with search and filters), collapsed by default so the page reads as a
summary. Clicking a bar filters the list under it and opens it; a list the
viewer opens stays open across the automatic refresh.
Each section names its **source** (the Sheet tab, the `ops/` mirror file and
its git history) and each row links to the mirror file it lives in plus a
repository search for its `task_id` (or `ts` for inbox rows), so a row's
history is one click away. Repo paths inside text (`data/...`, `ops/...`)
become links.

Sections: Overview (needs you, runs this week, success rate, pending sync,
inbox candidates), Runs, Inbox, Decisions, one block per skill from
`panels.yaml` (panels sharing a `section` form one block: `count_by`/`latest`
panels are the glance, `list` panels the detail), Skills, Agents. A new skill
panel should follow the same rule: at least one glance panel and one list
panel with `links`/`task_field`.
The Key deliverables block is a `panels.yaml` entry like the others
(`source: sheet:deliverables`, no owning skill); a repo path in its `link`
column opens the file in the repository.
The `agents` tab is optional: it appears after the first `/sync-mirror` that
runs the agents projection. Until then (or if it cannot be read) the Agents
section shows "No agents yet." and nothing else is affected.

On phones (below 600px) the header stays on one row, tiles run two per row,
tables become label/value cards, the section nav scrolls sideways, and bar
labels drop the `<prefix>-` part of skill names (the full name stays in the
hover title). On touch screens the icon links, small buttons and list
toggles get a target of about 40px. Check a change at 390px wide before
republishing.

## Popups: details, origin session, status

Every inbox item (a **Details** button, also in *Needs you*), every run-log
row and every row of a skill panel opens a popup with the whole record and
three ways to go on:

- **Open origin session**: close-run adds `"session"` to the log summary
  JSON (`.claude/skills/close-run/scripts/session-ref.sh`): a
  `https://claude.ai/code/session_...` link, or `local:<id>`, shown as a
  `claude --resume <id>` command to copy. An inbox item reaches its run
  through the `task_id` it names (`.claude/rules/data.md` § Inbox rows); a
  run logged before this existed offers "Find session in commits" (commit
  trailers carry the session link).
- **Copy continue prompt** (for a `manual` item, its ready prompt) and
  **New session** (claude.ai/code). A page cannot send a message to a
  session or open one with a prompt filled in, so the prompt is copied.
- **Status** (inbox only, Sheet data source): Reopen / In progress / Mark
  done write the `status` cell with `update_values`, after re-reading the
  row and checking it still holds the same `ts` and `request`. The next
  `/sync-mirror` pulls the new status into `ops/inbox.jsonl`.

`update_values` is granted per tool, not per Sheet: the page only ever
writes the `status` cell of the central Sheet's `inbox` tab.

## Placeholders

Substituted by `setup-assistant` in a copy of `index.html` before publishing
(the repo file keeps the placeholders):

| Placeholder | From `config/assistant.yaml` |
|---|---|
| `{{display_name}}` | `assistant.display_name` (`CONFIG.assistantName`) |
| `{{dashboard_title}}` | `dashboard.title`; when empty use `<display_name> — Dashboard`. It is the `<title>`, the page heading and the artifact title |
| `{{prefix}}` | `assistant.prefix` |
| `{{spreadsheet_id}}` | `sheets.spreadsheet_id` |
| `{{data_source}}` | `dashboard.data_source` (`sheet` or `db`) |
| `{{sheets_connector_name}}` | `sheets.connector_name` (the connector's display name in Settings > Connectors) |
| `{{repo_url}}` | `git remote get-url origin`, as `https://github.com/<owner>/<repo>` (no `.git`). Left as a placeholder, the page shows source paths without links |
| `{{repo_branch}}` | `git.ops_branch` (where the `ops/` mirror lives) |

Also check `CONFIG.sheetsServer` (default `"Google Sheets"`): it must be the
Google Sheets connector's **display name** as the titular sees it in
claude.ai Settings → Connectors, and must match the `server` in the
capability declaration below. A connector whose tools appear as
`mcp__<name>__get_values` usually has display name `<name>` with underscores
read as spaces; for a UUID-named server, ask the titular.

At the same time, `sync-mirror` (or `setup-assistant` on first publish) writes
the JSON form of `panels.yaml` into `<script id="panels">`.

## First publish (setup-assistant, artifacts MCP)

1. Build the page: copy `index.html`, substitute the placeholders, fill the
   panels block.
2. Publish it as a new artifact: `publish_files` (preferred, from the
   substituted file) or `publish_version` with `content`, `title:
   <dashboard.title, or "<display_name> — Dashboard" when empty>`, `icon: "chart"`, no slug. Keep the returned
   `slug`, `version` and `url`.
3. Declare the capabilities (new page: publish first, then declare). Call
   `read_declaration` for the slug, then `declare_capabilities` with
   `base_version` = that version and the entry of `<script id="capabilities">`
   that matches `data_source`:
   - `sheet`:
     `{"mcp":{"servers":[{"server":"Google Sheets","tools":["get_values","append_values","update_values"]}]}}`
     Leave out `append_values` to make the inbox form read-only by design,
     and `update_values` to hide the status buttons of the item popup.
   - `db`: `{"db":{},"user":{}}`
   `declare_capabilities` publishes a new version; use its version from now on.
4. Store the URL: `dashboard.artifact_url` in `config/assistant.yaml` and the
   `dashboard_url` key in the `system` tab (and `ops/system.yaml`).
5. Tell the titular to open the URL once: claude.ai asks each viewer to allow
   the Google Sheets connector for this page on the first call. Viewers outside
   the organization never get connector access (`mcp` resolves `null`).

## Republish after a change (sync-mirror)

When `panels.yaml` or `index.html` changes:

1. `get_artifact` (or `read_artifact`) with the slug from
   `dashboard.artifact_url` to get the live `version` and its `read` value.
2. Small change (only the panels block): `edit_version` with `base_version`,
   replacing the old `<script id="panels" ...>...</script>` text with the new.
   Whole page changed: rebuild it as in "First publish" step 1 and send it with
   `publish_files` / `publish_version` plus `slug` and `base_version`.
   Omit `title` and `icon` to keep them. If `read` is `users`, `org` or
   `public`, pass it as `shared_live`.
3. On a version conflict, read again and redo the change on the live page;
   never resend old content with a new base_version.
4. If `data_source` changed, call `declare_capabilities` again with the new
   whole declaration. Gaining a capability: declare first, then publish code
   that uses it. Losing one: publish first, then declare.

## Fallback: artifact DB (`data_source: db`)

Use it when the Sheets connector capability is unavailable for the page (for
example the connector is not offered to artifacts in the organization, or the
viewers who need the page have no Sheets connector):

1. Set `dashboard.data_source: db` in `config/assistant.yaml` (through
   `setup-assistant`).
2. Republish with `{{data_source}}` = `db` and declare `{"db":{},"user":{}}`.
3. `sync-mirror` then mirrors the tabs into the artifact DB with the artifacts
   MCP `db_write` (slug = the dashboard's), from the Sheet or, when the Sheet
   is unreachable, from the `ops/` mirror:

| Collection | Document path | Keys (same as the Sheet columns) |
|---|---|---|
| `log` | `log/<task_id>` | ts, assistant, skill, task_id, trigger, model, effort, status, summary, link, pending_sync |
| `decisions` | `decisions/<date>-<skill>-<n>` | date, skill, decision, rationale_link, status |
| `inbox` | `inbox/<id>` (id = `<ts compact>-<slug>`; rows added by the page get a generated id) | ts, source, request, target_skill, status, result_link |
| `system` | `system/<key>` | key, value |
| `skills` | `skills/<name>` | name, kind, role, function, model, effort, storage, dashboard, last_run, status |
| `agents` | `agents/<name>` | name, skill, mode, trigger, runner, status, plan, last_run, runs_30d, ok_30d, review_open, flag |
| panel tabs | `<tab>/<row key>` | the tab's columns |

Rules for `sync-mirror`:
- Values are strings, as in the Sheet. Document ids use only letters,
  digits and `_ - . ~ : @ +`; replace anything else with `_`.
- `db_write` takes at most 50 ops per call; every op on an existing document
  needs `ifVersion` (read it with `db_list`/`db_query` first). Send one call
  at a time and wait 2 s between large calls.
- The database holds at most 25,000 documents: keep the newest 500 `log`
  documents and the newest 200 `done` inbox items; delete older ones.
- The page writes new inbox items into `inbox` (source=dashboard,
  status=open). `process-inbox` (or `sync-mirror`) copies them to the Sheet
  `inbox` tab and `ops/inbox.jsonl`, then updates the DB document's status.
- By default any member at Contributor level or above can write; Viewers and
  Commenters see the form as read-only.

## Data handling

Everything the page shows comes from the Sheet or DB and is set with
`textContent`; links render only when they start with `https://`. The
`request` of an inbox item added from the dashboard ends with a
`priority: <normal|high|low>` line, because the inbox schema has no priority
column. A manual inbox item gets a "Copy prompt" button when its request has a
line starting with `prompt:` (everything after it is copied).
