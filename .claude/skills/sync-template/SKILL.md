---
name: sync-template
description: >-
  Brings changes of the ai-native-assistant template (rules, hooks, system
  skills, dashboard source, docs, templates) into an assistant built from it,
  with a 3-way merge that keeps the assistant's own changes, and can package
  the assistant's local improvements to those files as a patch for the
  template. Use when the titular says "sync with the template", "atualiza do
  template", "puxa as mudanças do boilerplate", "what changed in the
  template", "manda essa melhoria para o template". Needs a `!maintenance`
  turn (it writes protected paths). Never touches the assistant's own
  config, prefix skills, tasks, agents, panels, ops/ or data/.
user-invocable: true
disable-model-invocation: false
metadata:
  kind: system
  requires: []
---

# sync-template

Runs inline, in a `!maintenance` turn (the guard protects rules, hooks,
`CLAUDE.md`, `config/` and `templates/`). What is template-owned is listed in
`manifest.txt` (the template's copy wins). State: `config/template-lock.json`
(`repo`, `ref`, `base` = the template commit last synced). Script:
`python3 .claude/skills/sync-template/scripts/sync_template.py <cmd>`.

## Pull: template -> this assistant

1. **Base.** No `config/template-lock.json` yet (first sync): run
   `guess-base` (it compares the last 60 template commits with this tree and
   lists the closest) and use its `best` as `--base <sha>`; say which commit
   and how many files differ.
2. **Status.** `status [--base <sha>]`. It lists `changes` (`add`,
   `update`, `delete`, `merge`, plus `deleted-locally`/`removed-upstream`,
   which it only reports) and `local_only` (template files this assistant
   changed and the template did not). Nothing to change: report "up to date"
   and stop.
3. **Ask once** (AskUserQuestion, in `assistant.language`): the number of
   files per action, the paths of `merge` items, and whether the change
   touches rules, hooks or the run protocol. Options `Apply` / `Not now`.
4. **Apply**, on a new branch from the current one
   (`chore/template-sync-<YYYYMMDD>`): `apply [--base <sha>]`. Exit 2 means
   conflicts: open each listed file, resolve the `<<<<<<< local` /
   `>>>>>>> template` blocks keeping both intents, and say what you chose.
5. **Check**: `python3 -m py_compile .claude/hooks/*.py`;
   `python3 .claude/skills/close-run/scripts/bookkeep.py --self-test`;
   every skill named in `CLAUDE.md` § Where things are exists. A hook that
   fails to compile blocks the commit: fix it or revert that file.
6. **Commit and PR**: `chore(template): sync to <short sha> (<kit_version>)`
   with the written files and `config/template-lock.json`, push the branch,
   open a pull request (`git.structural_changes`). Mention
   `republish_dashboard: true` (the dashboard artifact must be republished
   after the merge: `/sync-mirror`).

## Push: this assistant -> template

When the titular wants a local improvement of a template file to go
upstream: `contribute <scratch>/template.patch` writes the diff (base ->
this tree) of every template-owned file changed here. Review it with the
titular: drop hunks that are specific to this assistant (names, prefix,
Sheet ids, personal data). Applying it in a clone of the template
(`git apply --3way`), on a branch, and opening the PR there is an
`approval` action: ask with `[gate:<task_id>]` first.

## Rules

- Instance-owned files are never written: `config/assistant.yaml` (except
  `assistant.kit_version`, set from the template), `dashboard/panels.yaml`,
  `.claude/skills/<prefix>-*`, `tasks/*.yaml`, `agents/<name>/`, `ops/`,
  `data/`.
- A file deleted upstream and changed here, or deleted here and changed
  upstream, is reported, never forced.
- Log: one line, skill `sync-template`, summary
  `Synced template <old>..<new>: <w> files, <c> conflicts.`, link = the PR.
