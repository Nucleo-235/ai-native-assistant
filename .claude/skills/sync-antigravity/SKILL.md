---
name: sync-antigravity
description: >-
  Regenerates and checks the Google Antigravity view of this assistant
  (AGENTS.md, .agents/), commits and pushes it. Use for "sync antigravity",
  "atualiza o antigravity", "prepara para usar o antigravity", before
  switching to Antigravity (e.g. when Claude credits run out), or when
  --check reports it out of date. Also reports skill descriptions over the
  length limit. Not for: editing rules or skills (manage-skill, !maintenance).
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  requires: []
---

# sync-antigravity

Runs inline (main-assistant routes "sync/prepare Antigravity" requests here;
the titular can call `/sync-antigravity` directly). Run protocol: start with
`/open-run` (skill `sync-antigravity`), end with `/close-run`.

The `antigravity-sync.py` hook already regenerates the view at session start
and after edits, and stages it at every commit. This skill is the explicit
version: it makes sure the view is current **and on the remote**, so a
checkout pulled on the titular's machine is ready for Antigravity.

## In Antigravity

Run only step 3 (`--check`) and report. Do not regenerate, commit or push
there: `AGENTS.md` and `.agents/` are not written from Antigravity
(`templates/antigravity/adapter.md`, limit 2).

## Procedure

1. **Update.** `git pull --ff-only` on the current branch. If it fails
   (diverged, conflicts, no upstream), skip it and say so; never merge,
   rebase or force.
2. **Regenerate.** `python3 scripts/sync-antigravity.py`. It prints
   `Updated: <files>` or `already up to date`.
3. **Check.** `python3 scripts/sync-antigravity.py --check`. Keep the lines:
   out-of-date files (should be none after step 2), `ERROR` skill
   descriptions over 1024 characters, the count over the 600 target.
   Description problems do not stop the skill: they are reported for a later
   `manage-skill` run (`.claude/rules/skills.md` § Description).
4. **Commit and push**, only when step 2 changed files:
   - stage by name: `git add -- AGENTS.md .agents`
   - `git commit -m "chore: regenerate Antigravity view"` (with the
     attribution lines the session requires)
   - `git push -u origin HEAD`; never `--force`. A failed push stays local and
     goes to `Needs you`.
   Never stage anything else: other pending changes belong to their own run.
5. **Report** in `assistant.language`, three lines:
   `Done:` regenerated files (or "already current") and the commit/push;
   `Recorded:` the log line;
   `Needs you:` a failed pull or push, description `ERROR`s, and, when the
   titular is about to switch, "pull this branch on your machine before
   opening Antigravity" with the branch name.
6. **Close** with `/close-run`: `status=ok` (or `partial` when the pull or
   push failed), summary
   `Antigravity view <regenerated: n files|current>; <e> descriptions over limit.`,
   `link` = the commit URL when pushed, else empty.

## Data rules

Writes only `AGENTS.md` and `.agents/`, through the script. Reads `CLAUDE.md`,
`.claude/rules/`, `templates/antigravity/adapter.md` and skill frontmatter.
No connector, no Sheet, no personal data.

## What to log

`{"files":<n>,"desc_errors":<e>,"pushed":<true|false>}` in the summary tail.
