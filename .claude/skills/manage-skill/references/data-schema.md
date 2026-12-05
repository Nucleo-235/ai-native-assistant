# Data schema (manage-skill steps 4, 6, 7)

## Designing entities

An entity is a thing the skill produces or tracks across runs, at one
granularity. Ask: "what will the titular want to list, count, or reuse?"

1. One entity per granularity (`one_row_per`). Don't mix a form and its
   answers in one row: answers repeat per form and are reused, so they are
   their own entity.
2. A key field (`key: true`) per entity; child entities carry the parent key.
3. Dates as `date` or `datetime` (ISO 8601 UTC). Status as `enum` with values.
4. A credential or a third-party document is `type: url, sensitive: true`:
   a link to where it already lives. Never a copy, never a field with the
   content. Personal data too under `data.sensitive_policy: link-only`; under
   `private-repo` it may be a plain field when the entity's storage is `repo`,
   never `sheet`.
5. Retention: `keep` (default), `days:<n>`, or `until:<event>`.
6. No entity at all is fine: many skills only need the central log line.

## Field types

| type | Meaning | csv header / Sheet column |
|---|---|---|
| `string` | short text, ids | as is |
| `text` | long text (no personal data) | as is |
| `int`, `number` | numeric | as is |
| `bool` | true/false | `TRUE`/`FALSE` in Sheets |
| `date`, `datetime` | ISO 8601 UTC | as is |
| `enum` | one of `values` | as is |
| `url` | link; with `sensitive: true` it is the only allowed form of sensitive data | as is |
| `json` | small nested object | serialized string |

## File format

```yaml
entities:
  <entity>:
    one_row_per: <plain words>
    fields:
      - {name: <field>, type: <type>, key: true}
      - {name: <field>, type: enum, values: [a, b]}
      - {name: <field>, type: url, sensitive: true}
    retention: keep
    storage: {where: repo, path: data/<prefix>/<role>/[<function>/]<entity>.jsonl}
```

`storage` shapes:

| where | shape |
|---|---|
| `repo` | `{where: repo, path: data/<prefix>/<role>/[<function>/]<entity>.jsonl}` (or `.csv`) |
| `sheet` | `{where: sheet, sheet_id: "<id>", tab: <entity plural>}` |
| `drive` | `{where: drive, folder_id: "<id>"}` (documents; rows are not stored) |
| `both` | `{where: both, path: ..., sheet_id: "<id>", tab: ...}` (repo + sheet) |
| `none` | `{where: none}` (entity documented, not persisted) |

`metadata.storage` in SKILL.md repeats each entity's `storage` exactly.

## Creating storage (step 7)

Run each and record the ids. Use `jsonl` unless the titular asked for csv.

**repo**
1. `mkdir -p data/<prefix>/<role>/[<function>/]`
2. jsonl: create the empty file `<entity>.jsonl`.
   csv: write one header line with the field names in schema order.

**sheet** (one spreadsheet per skill, one tab per entity)
1. If another entity of this skill already has a `sheet_id`, reuse it.
2. Else create the spreadsheet titled `<display_name> - <skill name>`: via the
   Drive connector (`create_file` with mime type
   `application/vnd.google-apps.spreadsheet`, parent `drive.roles.<role>` or
   `drive.root_folder_id` when set). If no connector can create it, ask the
   titular to create an empty one and paste the id (`AskUserQuestion`).
3. Sheets connector (`<sheets.mcp_server>__update_spreadsheet`): add a tab
   named `<tab>`; then `update_values` on `<tab>!A1` with the header row
   (field names in schema order); freeze row 1.
4. Record `sheet_id`, `tab`.

**drive**
1. Role folder: `drive.roles.<role>` in `config/assistant.yaml`. Missing:
   create folder `<role>` under `drive.root_folder_id` (Drive connector
   `create_file`, folder mime type) and write the id to `drive.roles.<role>`.
2. Function subfolder when the entity belongs to a function skill:
   `<function>` under the role folder.
3. Record `folder_id`.

**both**: do repo and sheet.

Failures: keep the entity on `repo`, write a note in the summary
(`"storage_pending":{"answer":"sheet"}`) and under `Needs you:`.

## Example: exec-compliance-answer-questionnaire

```yaml
entities:
  form:
    one_row_per: client security form
    fields:
      - {name: form_id, type: string, key: true}
      - {name: client, type: string}
      - {name: received_at, type: date}
      - {name: due_at, type: date}
      - {name: status, type: enum, values: [open, in_progress, sent]}
      - {name: document_link, type: url, sensitive: true}
    retention: keep
    storage: {where: repo, path: data/exec/compliance/answer-questionnaire/form.jsonl}
  answer:
    one_row_per: question answered in a form
    fields:
      - {name: answer_id, type: string, key: true}
      - {name: form_id, type: string}
      - {name: section, type: string}
      - {name: question, type: text}
      - {name: answer, type: text}
      - {name: evidence_link, type: url}
      - {name: reused_from, type: string}
    retention: keep
    storage: {where: sheet, sheet_id: "<id>", tab: answers}
```
