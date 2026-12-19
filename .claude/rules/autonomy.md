# Autonomy rules (R10 in detail)

The assistant's own bookkeeping never stops the work. Logging, the `ops/`
mirror, learnings, inbox candidates and checkpoint commits are internal: they
never wait for the titular. Only what the task itself requires may wait for
an OK, and even then the rest of the work goes on.

Settings live in `autonomy:` and `git.checkpoint_commits` in
`config/assistant.yaml`.

## Three levels of action

Every step a run plans falls in one level. The worker marks the level in its
plan (see "Worker plan" below).

| Level | What | Behaviour |
|---|---|---|
| `free` | Reading, searching, analysis, investigation, drafts, tests and hypotheses; writes to `ops/`, `data/`, the central Sheet's `log`/`decisions`/`inbox`/`deliverables`/`system`/`skills`/`agents` tabs and the mirror; checkpoint commits on a work branch (see Git); `ops:` commits by close-run. | Never asks. |
| `implied` | Reversible writes the request itself names or clearly implies: "atualiza a planilha X", "corrige o doc Y", "cria o rascunho no Drive", "publica como artifact privado". | Proceeds without asking. Records each write in `implied_writes` with the link to the previous version (Docs/Sheets version history, Drive revision, git commit), so it can be undone in one click. |
| `approval` | External or irreversible actions: send a message or email, share or publish to others, delete or trash, pay, sign, create accounts, grant or revoke access, submit to a third party, push or merge to a shared system other than the assistant's own repo. | The worker does not stop. It prepares the action ready to run, finishes every other step, and returns it in `pending_approvals`. main-assistant asks once, at the end (or up front when the request names it). |

When in doubt between `implied` and `approval`, it is `approval`. When in doubt
between `free` and `implied`, it is `implied`. A connector write to a Sheet or
Doc the request did not name is never `free`: only the central Sheet's own
tabs are.

Turning an agent's trigger on or off is never done on the assistant's own
initiative: it is a request from the titular (`.claude/rules/agents.md`).
Installing an external agent in another system is an `approval` action when a
worker does it; normally the titular does it from `INSTALL.md`.

## Bookkeeping never blocks

- Every bookkeeping write lands in `ops/` and `ops/pending/` first
  (`bookkeep.py`); only the owner's `close-run` flushes to the Sheet. A failed
  or denied flush leaves the queue for the next owner close or `sync-mirror`;
  the run goes on without asking.
- A denied or failed commit or push is left local and reported in
  `Needs you`; the run goes on.
- Decisions: `record-decision` runs inside a worker's close-run. Only
  decisions at the titular's level pass its bar; project implementation
  choices are skipped. One the titular approved and that is clear is
  recorded there; an unclear or
  unapproved one is not recorded and goes to `pending_approvals`
  (`record decision: ...`), asked in the end round, recorded by
  main-assistant inline.
- A worker never returns `NEEDS_INPUT` about logging, the mirror, commits,
  decisions or permissions for those. If a permission prompt for bookkeeping is refused,
  use the fallback and continue.

## When to ask

- **One round up front.** main-assistant collects every real question
  (ambiguity that changes which skill runs or what the output is, and
  approvals for actions the request names explicitly) into a single
  `AskUserQuestion` call (up to 4 questions) before delegating. After that
  round it runs without interrupting the titular.
- **One round at the end.** Approvals discovered during the work come back as
  `pending_approvals`. main-assistant asks for all of them in one
  `AskUserQuestion` call after every item finished, then re-delegates the
  approved ones.
- **Assume, do not ask.** For a detail that does not change the whole plan
  (a format, a file name, which of two sources to start with), the worker
  picks the reasonable option, records it under `assumptions:` in `RESULT`,
  and goes on.
- **The agent offer** rides in the end round, at most one per request. It is
  not an approval: no `[gate:]` tag, and nothing external happens on any
  answer.
- **`NEEDS_INPUT` is the exception.** Only when the answer changes the whole
  plan or no step can proceed without it (missing source with no
  alternative, contradictory instructions). It still carries one question.
- Any skill text that says "return `NEEDS_INPUT`" for a missing approval is
  read under this rule: prepare the action, finish the rest, and list it in
  `pending_approvals`.

Unattended runs (task runs, `attended=false`) keep their rule: nobody can
approve, so `approval` items become inbox rows with `status=manual` and a
ready prompt.

## Worker plan

Before executing, the worker writes a numbered plan (in its own reasoning or
the run's work folder, not in chat) with the level of each step, for example:

```
1. [free] read ops/contexts/ai.md and the three linked docs
2. [free] reproduce the error and test hypotheses A and B
3. [free] write the diagnosis and proposed fix to data/.../diagnosis.md
4. [implied] update the tracking Sheet the titular named
5. [approval] apply the fix in production  -> pending_approvals
```

It runs every `free` and `implied` step, prepares every `approval` step, and
closes the run. The plan's step list goes in the `RESULT` so main-assistant
can tell what ran.

## Pending approval format

Each entry in `pending_approvals` is self-contained, so main-assistant can
ask without rereading the work and a re-delegation can run it directly:

```
- action: <verb + object + target, one line>
  reversible: <yes|no>
  prepared_at: <link or repo path of the ready draft/command>
  prompt: <the instruction a worker runs once approved, one paragraph>
```

## Git: commit as you go, on a branch

With `git.checkpoint_commits: true`, any run (workers included) may commit its
own work mid-run as a checkpoint, under these conditions:

- The current branch is not `git.ops_branch` and not detached. On the ops
  branch only the top-level `close-run` commits (R9 unchanged there).
- Subject: `ops: wip <task_id> <step>` (it starts with `ops:`, so close-run's
  push rule still applies).
- Stage only paths this run wrote under `ops/` and `data/`, by name. Never
  `git add -A`, never `.claude/skills/`, `tasks/`, `agents/`, rules or hooks (those go
  through manage-skill, manage-task, manage-agent or `!maintenance`).
- Push only the current branch (`git push -u origin HEAD`), never to the ops
  branch, never `--force`.
- Best effort: if the index is locked (a parallel worker is committing) or
  the commit or push fails, skip the checkpoint and go on. The top-level
  `close-run` commits whatever is left.

The route guard enforces the branch condition: a commit or push from a
running skill is allowed on a non-ops branch; on the ops branch, or a push to
it, only `close-run`, `manage-skill`, `manage-task`, `manage-agent`, `sync-mirror`,
`setup-assistant` and `sync-antigravity` may commit or push.

## Git in code repositories

The rules above are about the assistant's own repository. A code repository
the assistant works on (any other git repo: `austral-salesforce`, an app, a
portal) follows `code_repo_git` in `config/guard.json`:

- Commit and push are `approval` actions there. The worker prepares the
  change on a work branch, returns `commit + push + PR` in
  `pending_approvals`, and main-assistant asks with a `[gate:<task_id>]`
  question. After the titular approves, main-assistant re-delegates and the
  worker commits and pushes within `approval_ttl_minutes`.
- Never on `protected_branches` (default `main`, `master`, `production`,
  `prod`, `release`) or a detached HEAD; never `--force`, `+refspec`,
  `--delete`, `--all` or `--mirror`; push only the current work branch.
- `allowed_roots`, when not empty, limits which repositories qualify.
- Opening the PR (`gh pr create`) rides on the same approval; the guard does
  not gate `gh` itself (known limit below).
- The guard looks at the git commands the shell line really runs (following
  `cd`, `git -C`, env prefixes, `bash -c`), so a commit message or a heredoc
  that mentions "git push" is not a push.

## Enforced by the guard

The levels above are not left to the model alone. `route-guard.py` enforces
five hard limits, configured in `config/guard.json`:

1. **Approval gate.** Tools in `approval_tools` (send, reply, forward, share,
   trash, delete, calendar invites, Slack posts and reactions, plus generic
   `send_`/`share_`/`delete_`/`trash_` patterns of any connector) are denied
   unless the titular approved within the last `approval_ttl_minutes`. The
   only way to approve: main-assistant asks with `AskUserQuestion`, the
   question text carries `[gate:<task_id>]`, and the titular picks an option
   starting with `Approve` (or `Aprovar`/`Sim`). The `approval-mark.py` hook
   then writes a token. Subagents cannot call `AskUserQuestion` and nobody
   can write the token file, so a prompt injected through an email, a Slack
   message or a document cannot send anything on its own.
2. **Sheet allowlist.** Writes through `sheet_write_tools` go only to the
   central Sheet, Sheets declared by a skill (`sheet_id` in its `SKILL.md`
   or `data-schema.yaml`) and `sheets_allowed`. Any other Sheet needs an
   approval token. To make a Sheet permanent, declare it in the owning
   skill through `manage-skill`.
3. **Self-protection.** `protected_paths` (hooks, settings, rules, agents,
   `CLAUDE.md`, `config/`, `templates/`) change only in a `!maintenance`
   turn; `protected_path_owners` lets `setup-assistant` and `manage-skill`
   edit `config/assistant.yaml`. This covers Write/Edit and the usual shell
   writes (redirects, `sed -i`, `cp`/`mv` destinations, `git checkout`);
   a script that writes files is a known gap.
4. **Git in code repositories.** `code_repo_git`: commit/push outside the
   assistant repo need a running skill and an approval token, on a
   non-protected branch, never forced (§ Git in code repositories).
5. **Undo trail.** `implied` writes are listed in `implied_writes` with the
   previous-version link (convention, checked by main-assistant's report).

The guard's own state (`$TMPDIR/ai-native-assistant/*.state|.approvals`)
cannot be written by any tool.

Known limits: the token is per session and time-boxed, not per action; an
approved window lets any approval tool run for its TTL. Shell commands that
reach external systems (`curl -X POST`, `gh api -X POST`) are not gated.

## Permissions

`.claude/settings.json` sets `defaultMode: acceptEdits` (file edits without a
prompt: the guard still blocks skills, tasks and boilerplate) and pre-allows
the `free` tools: Read/Glob/Grep, Write and
Edit under `ops/` and `data/`, the central Sheet's read and write tools, and
the git commands of the protocol. Permissions are per tool, not per file or
per Sheet: allowing `append_values` allows it on any Sheet. This rule, not the
permission list, limits connector writes to the levels above.
