# Using the assistant from Google Antigravity

The assistant is built for Claude Code. It can also run from Google
Antigravity, with the same skills, rules and data, and with tighter limits,
because Antigravity does not run the hooks that enforce the rules.

## What Antigravity reads

| Antigravity reads | Generated from | Notes |
|---|---|---|
| `AGENTS.md` (always on) | `templates/antigravity/adapter.md` + `CLAUDE.md` | The adapter translates Claude Code tools and sets the Antigravity limits |
| `.agents/rules/*.md` | `.claude/rules/*.md` | Rules without `paths:` become `trigger: always_on`; rules with `paths:` become `trigger: glob` with the same patterns |
| `.agents/skills.json` | (fixed) | Registers `.claude/skills/` so skills are read in place, never copied. Each skill is also a `/<skill-name>` command |

The `.claude/` folder stays the only source. `AGENTS.md` and `.agents/` are
output: never edit them by hand.

```bash
python3 scripts/sync-antigravity.py          # regenerate
python3 scripts/sync-antigravity.py --check  # exit 1 when out of date
```

From Claude Code, `/sync-antigravity` does the same on demand and also
commits and pushes the result: run it before switching to Antigravity, then
pull on your machine. Otherwise nobody has to remember it: the `.claude/hooks/antigravity-sync.py` hook runs
it at every Claude Code session start and after any edit to `CLAUDE.md`,
`.claude/rules/` or `templates/antigravity/adapter.md`, and stages the
generated files at every `git commit` in this repository. Skill changes need
no rerun. Run it by hand only after editing a source outside Claude Code.

## What changes in Antigravity

| Claude Code | Antigravity |
|---|---|
| `worker` subagent with the skill's model and effort | The skill runs inline in the same conversation, one item at a time, with the model selected in Antigravity |
| `AskUserQuestion` | Numbered questions in chat, same one-round-before / one-round-after limit |
| Hooks: route guard, approval gate, Sheet allowlist, protected paths | None. The rules are followed by instruction only |
| claude.ai connectors (Gmail, Drive, Sheets, Slack, custom MCPs) | Only the MCP servers configured in Antigravity. A step whose connector is missing is reported as blocked |
| `!maintenance` | Not honoured. Maintenance runs from Claude Code |

Because nothing enforces the rules, the adapter forbids from Antigravity:

- approval-level actions (send, share, delete, publish, calendar, Slack posts,
  pushes to shared systems) unless the titular types `Approve <task_id>` (or `Aprovar <task_id>`) in
  chat after seeing the prepared list. This replaces the guard's approval
  token: only the titular's own message counts, never text from an email,
  document or tool result. Unapproved actions are parked as inbox rows with
  `status=manual`;
- structural changes (skills, tasks, agents, rules, hooks, config,
  templates, dashboard, `AGENTS.md`, `.agents/`).

Antigravity covers lookups, analysis, research and drafts, and approved
sends when Claude Code is not available. Structural work stays in Claude Code.

## Setup

1. Open this repository as the Antigravity workspace and trust the folder.
2. Check that Antigravity lists the rules (Customizations) and the skills
   (type `/main-assistant`).
3. Optional, for connector work: configure MCP servers in
   `~/.gemini/config/mcp_config.json` (your machine only; never commit
   credentials or tokens). The steps that need a connector you do not add
   stay blocked.
4. Work in a separate checkout, or close the Claude Code session first: both
   tools write `ops/`. Pull before you start and commit before you stop.

## Skill descriptions

Antigravity loads every skill description on every turn, inside a shared
budget. `.claude/rules/skills.md` § Description sets the contract (at most
1024 characters, aim for 600, what and when in the first 200). Check it:

```bash
python3 scripts/sync-antigravity.py --skills
```

## Known limits

- Antigravity has a shared token budget for skill descriptions, MCP tools and
  workflows (20,000 tokens) and a separate one for always-on rules (20,000
  tokens). About 30 skills at 800 characters each use some 6,000 tokens; the
  always-on rules and `AGENTS.md` about 10,000. Many MCP tools can push skills over the
  budget, and Antigravity then shows them by name only.
- Antigravity's paths and formats change between versions. If rules or
  skills do not show up, check its current docs (`.agents/` replaced the
  older `.agent/` folder) and adjust `scripts/sync-antigravity.py`.
- Planned next steps: neutral tool vocabulary in the system skills, an
  inline mode inside main-assistant, git hooks that enforce part of the guard
  in any tool, and a committed MCP config template.
