# FAQ

**Can I rename `main-assistant`?**
The display name (what reports and the dashboard show) is
`assistant.display_name` in `config/assistant.yaml`; set it at setup. The
skill id can also change: `git mv .claude/skills/main-assistant
.claude/skills/<new>`, set `assistant.skill: <new>` in the config, and update
the four files that name it: `CLAUDE.md`, `.claude/rules/routing.md`,
`README.md`, `docs/protocol.md`. The hooks read the id from the config.

**Why not `exec:compliance:answer-questionnaire`?**
Claude Code skill names allow only lowercase letters, digits and hyphens; the
`:` namespace exists only for plugins and only one level deep. The hyphenated
name carries the same three parts, and `metadata.role` / `metadata.function`
in the frontmatter keep them explicit.

**The guard denied a tool I needed.**
It means no skill has been invoked in this turn. Invoke `/main-assistant` (or
the specific skill), or start the prompt with `!direct` to skip routing for
that turn. If you are editing the boilerplate itself, start the prompt with
`!maintenance` (one turn), or run Claude Code with `ASSISTANT_GUARD=off`
(whole session).

**Does a headless task write to the Sheet?**
Only if the Sheets connector is available to that `claude -p` run. Usually it
is not, so the run writes to `ops/` with `pending_sync=true`; your next chat
run (or `/sync-mirror`) flushes it. To write directly, declare the same MCP
server in `.mcp.json`.

**Why does one request write so few log lines?**
The log is for you, not an audit trail of workers: one line per skill that
did work, saying what changed and what comes next. Workers return their line
to main-assistant instead of writing it, and the Sheet is written once per
request in a batch, so bookkeeping costs a few calls whatever the number of
workers. The log stays in the repository (`ops/log/`); the Sheet only gets
inbox rows, decisions, deliverables you confirmed and the runs of recurring
tasks and agents. `/digest` reads the repo log as "waiting on you / stuck /
delivered / decided".

**Which decisions get recorded?**
Yours, at your level: direction, policy, ownership, scope, budget, a
standing rule for the assistant. Implementation choices of a project (data
model, rules, ticket scope) stay in that project's own decision log; at most
a milestone pointer lands here.

**How do I get template updates into my assistant?**
`!maintenance /sync-template`. It merges the template's rules, hooks, system
skills, dashboard and docs into yours (3-way, your own changes kept), shows
what changes, asks once, and opens a pull request. The first time it finds
the template commit your assistant started from. `contribute` packages your
local improvements to those files as a patch for the template.

**Where does sensitive material go?**
Credentials and third-party documents (security forms, contracts) never
enter this repository or the Sheet: they stay on Drive or in the source
system and skills store the link (`sensitive: true` in `data-schema.yaml`).
Personal data follows `data.sensitive_policy`: `link-only` (default) treats it
the same way; `private-repo`, for a repository only the titular can read,
lets working context such as names and team structure live in
`ops/contexts/`. The Sheet never holds it.

**Can a skill store data outside the repo?**
Yes. At intake, `manage-skill` asks per entity: repo (`data/...`), its own
Google Sheet (one tab per entity), a Drive folder, both or none. The choice is
recorded in the skill's `metadata.storage` and `data-schema.yaml`.

**What about the Drive-synced variant for plain Claude sessions?**
Not in this template. The same structure (skills, protocol, Sheet, dashboard)
is meant to be mirrored to a Drive folder for sessions without a repository;
that is a separate project.

**Does it work in a Claude Code cloud session?**
Yes. The session clones the repo, so skills, rules and hooks load. Keep
`git.auto_push: true` so `close-run` pushes `ops:` commits to
`git.ops_branch`; structural changes go through a PR. The account's
connectors are available there, so cloud runs write to the Sheet directly.

**How do I see what the assistant did this week?**
Open the dashboard artifact (URL in `config/assistant.yaml`), or read
`ops/log/<YYYY-MM>.jsonl`, or filter the `log` tab of the Sheet.

**How do I find a deliverable from weeks ago?**
Ask for it by name or keyword ("open the pricing deck"). Key deliverables
(artifacts, repo documents, Google Docs/Slides/Sheets, Claude Docs) are
registered once, with a short stable id, in the `deliverables` tab and
`ops/deliverables.jsonl`; main-assistant looks there first. Confidential ones
live only in the mirror. The dashboard's Key deliverables block lists the
latest.

**Agent, skill, task, subagent: what is the difference?**
A skill is a procedure. A task is a schedule that runs one skill (or one
script). An agent is a skill plus a trigger plus a runtime, with a design
record (`agents/<name>/plan.md`) and a lifecycle. A subagent (`worker`,
`agent-planner`, `agent-builder`) is how the assistant delegates; it is not
something the assistant delivers.

**Why does the assistant offer to build an agent, and how do I stop it?**
When a function skill you run from chat repeats and shows a trigger (every
Monday, whenever a file arrives), main-assistant asks once, at the end of the
request: `Build agent` / `Later` / `Never for this skill`. `Never for this
skill` is final; `Later` asks again only after more runs and some days. The
thresholds are `agents.detect` in `config/model-policy.yaml`.

**Why two plans?**
AI-full is quick to build and costs tokens on every run. Deterministic-first
costs more to build and needs its own credentials, but runs for little or
nothing. You pick with both in front of you, so the cost is a choice and not
a surprise.

**Why does the deterministic plan ask for credentials?**
A script runs without Claude, so it cannot use the account's connectors. It
needs its own access. `agent.yaml` lists the names only; the values live in
GitHub secrets or the local keychain, never in the repository.

**What is an external agent?**
An agent that lives in another system, for example a script project bound to a
spreadsheet. The repository keeps its source and an `INSTALL.md`; you install
it. It can log each run to the Sheet, so it still shows on the scorecard.

**What do the flags on the Agents panel mean?**
`failing`: too many runs ended in error. `gate`: an AI agent that mostly found
nothing to do, so a script should check first. `promote`: an AI step rarely
changes the result, so it can become a script. `idle`: switched on but silent.
Thresholds are in `config/model-policy.yaml` under `agents.review`.

**Will the assistant change a running agent by itself?**
No. It offers once; `Later` and `Never for this flag` are kept. A re-plan goes
through the same two-plan choice as a new agent.

**Can mail or chat trigger an agent?**
Not as a push. Mail, chat and Sheets cannot call into the repository, so the
agent uses a `poll` trigger: a schedule plus a cheap check against a
watermark. Real events come from GitHub (pull requests, releases, issues,
`repository_dispatch`) or from an API call that fires a cloud task.

**How does the assistant keep token use low?**
What is loaded in every session is paid again in every turn and in every
worker, so it is kept small. `CLAUDE.md` holds short rule summaries and its
`Token discipline` section. `agents.md`, `tasks.md` and `skills.md` carry
`paths:` frontmatter and load only when those folders are touched. The
`main-assistant` and `close-run` bodies keep rare branches in `references/`.
A role context keeps its newest `contexts.learnings_keep` learnings (default
20); `bookkeep.py` rolls older ones into `ops/contexts/archive/<role>.md`,
which runs only grep (`bookkeep.py compact` does it on demand). Rules that
must hold for every run belong in the context's Facts or Rules, not in
Learnings. `MAX_MCP_OUTPUT_TOKENS` in `.claude/settings.json` sends large
connector results to a file. To see where tokens go, run `/context` and
`/usage`.
