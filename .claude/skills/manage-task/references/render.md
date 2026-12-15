# Rendering a task runner

Reference for `/manage-task`. Rendering is plain text substitution done with
Read + Write: read the template, replace each placeholder token (two curly
braces around the name, no spaces) with its value, write the result. No
external tooling, no templating engine. After writing, check that no
placeholder token is left in the output.

## The command line

Every runner executes the same command from the repository directory:

```
claude -p "/<skill> <args>" \
  --permission-mode <permission_mode> \
  --permission-prompts none \
  --allowedTools "<tool>,<tool>,..." \
  --output-format text
```

Flags verified with `claude --help` (Claude Code 2.1.328):

| Flag | Why |
|---|---|
| `-p` / `--print` | Non-interactive run. The prompt starts with `/<skill>`, so the skill is expanded, and the UserPromptSubmit hook opens the guard (its regex accepts `/<skill>` with an optional leading `Execute`). |
| `--permission-mode <mode>` | Choices: `acceptEdits`, `auto`, `bypassPermissions`, `manual`, `dontAsk`, `plan`. Tasks default to `dontAsk`. Never use `bypassPermissions` for a task. |
| `--permission-prompts none` | With `-p`, nobody answers prompts: anything that would prompt is denied instead of hanging. The permission mode still decides everything else. |
| `--allowedTools <tools...>` | Comma- or space-separated list. Render it as ONE argument with commas (`Skill,Read,Bash(git *)`): the flag is variadic, and a single argv entry keeps it from swallowing other arguments. |
| `--output-format text` | Plain text in the log. |

Never pass `--bare`: it skips hooks, CLAUDE.md auto-discovery, plugin sync and
keychain auth, which breaks both the guard and the run protocol. There is no
`--max-turns` and no dry-run flag in this version; to cap spend you may add
`--max-budget-usd <amount>` (print mode only) if the titular asks for it.

`allowed_tools` comes from the task YAML. Replace `mcp__<sheets-server>__*`
with `<sheets.mcp_server>__*` from `config/assistant.yaml` (for example
`mcp__<server-id>__*`). If `mcp_server` is still
`<fill>`, drop that entry and tell the titular the run will be mirror-only.

## The command line for `exec: script`

Tasks with `exec: script` (agents only, never on `cloud`) run no model and no
`claude -p` line. Every runner executes, from the repository directory:

```
python3 <script>
```

`<script>` is `agents/<agent>/scripts/run.py` (or the path in the task). The
secrets named in `env` are read from the environment: repository secrets on
github-actions, the local keychain on launchd (the script reads them; nothing
is written into the plist). A hybrid script calls `claude -p "/<skill> ..."`
itself, so github-actions also renders the Claude block (below).

## Placeholders

| Token | launchd | github-actions | cloud | Value |
|---|---|---|---|---|
| `label` | yes | | | `com.ai-native-assistant.<prefix>.<name>` (`prefix` from `config/assistant.yaml`) |
| `name` | | yes | yes | task name |
| `skill` | | | yes | skill name |
| `repo_dir` | yes | | | absolute repository path (`git rev-parse --show-toplevel`) |
| `home` | yes | | | absolute `$HOME` (launchd expands neither `$HOME` nor `~`) |
| `claude_bin` | yes | | | `command -v claude`, keep the symlink path (e.g. `/Users/me/.local/bin/claude`) so self-updates keep working |
| `prompt` | yes | yes | yes | `/<skill> <args>` (no trailing space when `args` is empty) |
| `permission_mode` | yes | yes | | from the YAML |
| `allowed_tools` | yes | yes | | comma-joined list |
| `schedule` | yes (dicts) | yes (UTC cron) | yes (cron) | see below |
| `log_path` | yes | | | `<home>/Library/Logs/ai-native-assistant/<name>.log` |
| `repo_url` | | | yes | `repo.url` in config, else `git remote get-url origin` |
| `schedule_human`, `timezone` | | | yes | e.g. `weekdays at 09:00`, `America/Sao_Paulo` (`readlink /etc/localtime`) |

Script variants (`exec: script`): templates `github-actions-script.yml.tmpl`
and `launchd-script.plist.tmpl`. They use `name`, `label`, `repo_dir`, `home`,
`log_path` and `schedule` as above; `prompt`, `permission_mode` and
`allowed_tools` are not used. Extra tokens:

| Token | Runner | Value |
|---|---|---|
| `script` | both script templates | the task's `script` path, relative to the repository |
| `on_block` | github-actions-script | the `on:` entries, indented two spaces, see "The `on:` block" |
| `env_block` | github-actions-script | one line per entry of `env`, indented 10 spaces: `NAME: ` followed by the GitHub expression for the secret of the same name (a dollar sign, double braces, `secrets.NAME`), written literally by the renderer. For a hybrid agent also an `ANTHROPIC_API_KEY` line of the same form. Empty otherwise (the template keeps one fixed line, so `env:` is never empty) |
| `claude_block` | github-actions-script | hybrid agents only: the steps "Set up Node" (`actions/setup-node@v4`, node 20) and "Install Claude Code" (`npm install -g @anthropic-ai/claude-code`), indented 6 spaces. Empty for deterministic agents |
| `trigger_human` | cloud | the trigger in words: `schedule (<schedule_human>)`, `GitHub event: <event>` or `API call (the task is fired by an HTTP request)` |

Escaping:
- plist: XML-escape `&` as `&amp;`, `<` as `&lt;`, `>` as `&gt;` in every value.
- workflow: `prompt` and `allowed_tools` sit inside single-quoted YAML
  strings; double any `'` in the value.
- Never put a value with a double hyphen into the plist header comment (the
  template's comment has no placeholders, keep it that way).

## Cron to launchd `StartCalendarInterval`

Cron fields, in order: `minute hour day-of-month month day-of-week`.
launchd keys: `Minute` (0-59), `Hour` (0-23), `Day` (1-31), `Month` (1-12),
`Weekday` (0-7, 0 and 7 are Sunday). A missing key means "every".

Per field:

| Cron form | Meaning | launchd |
|---|---|---|
| `*` | every | key omitted |
| `5` | single value | key with that integer |
| `1,15` | list | one value per entry (one dict each) |
| `1-5` | range | expanded to a list `1,2,3,4,5` |
| `*/15` or `0-30/10` | step | expanded to a list (`0,15,30,45`; `0,10,20,30`) |
| `MON`, `JAN` names, `@daily` and other macros | not supported | rewrite as numbers first (`@daily` = `0 0 * * *`) |

Build one `<dict>` per combination (cartesian product of the expanded
restricted fields). Example `0 9 * * 1-5`:

```xml
        <dict><key>Minute</key><integer>0</integer><key>Hour</key><integer>9</integer><key>Weekday</key><integer>1</integer></dict>
        <dict><key>Minute</key><integer>0</integer><key>Hour</key><integer>9</integer><key>Weekday</key><integer>2</integer></dict>
        <dict><key>Minute</key><integer>0</integer><key>Hour</key><integer>9</integer><key>Weekday</key><integer>3</integer></dict>
        <dict><key>Minute</key><integer>0</integer><key>Hour</key><integer>9</integer><key>Weekday</key><integer>4</integer></dict>
        <dict><key>Minute</key><integer>0</integer><key>Hour</key><integer>9</integer><key>Weekday</key><integer>5</integer></dict>
```

`30 8,17 1 * *` gives two dicts: `{Minute 30, Hour 8, Day 1}` and
`{Minute 30, Hour 17, Day 1}`.

Edge cases:
- Day-of-month and day-of-week both restricted: cron runs when EITHER
  matches, launchd needs both inside one dict. Emit the product with `Day`
  (no `Weekday`) plus the product with `Weekday` (no `Day`).
- More than 100 dicts (e.g. `*/5 * * * 1-5` gives 12 x 5 = 60, fine; `*/1`
  minutes is not): stop and propose `StartInterval` seconds instead, or a
  coarser schedule.
- `* * * * *` (every minute) is not allowed for a task.
- launchd uses local time, same as the YAML.
- Asleep at the scheduled time: launchd runs the job once on wake. Powered
  off: the run is skipped.

## The `on:` block (github-actions)

`trigger.type: schedule` or `poll`: the existing form, converted to UTC.

```yaml
  schedule:
    - cron: "<utc cron>"
```

`trigger.type: event`: one entry per `trigger.event`, replacing `schedule`.
A plain event name maps to itself (`pull_request`, `issues`, `release`):

```yaml
  pull_request:
```

`repository_dispatch:<type>` (how a webhook or external system calls in)
renders as:

```yaml
  repository_dispatch:
    types: [<type>]
```

`workflow_dispatch` is always added by the template.

## Cloud triggers

A cloud scheduled task fires on a schedule (at most once an hour), a GitHub
event (`pull_request`, `release`, `issue`) or an API call. `trigger.event`
holds one of `pull_request | release | issue | api`; `trigger_human` names it
in the printed instructions. The cloud run always starts a Claude session
with the account's connectors, so `exec` is `skill` there. A `poll` trigger is
rendered as a schedule; the watermark logic lives in the agent's script or
skill.

## Cron for GitHub Actions

GitHub evaluates cron in UTC and may delay a scheduled run by several
minutes. Convert the hour (and, if it crosses midnight, the day fields) from
local time to UTC using the current UTC offset, and write in `notes` of the
YAML that daylight-saving changes shift the run by one hour until the task is
re-rendered. Minimum interval: 5 minutes.

## Loading the launchd job

```bash
mkdir -p "$HOME/Library/Logs/ai-native-assistant" "$HOME/Library/LaunchAgents"
plutil -lint tasks/runners/out/<name>.plist
cp tasks/runners/out/<name>.plist "$HOME/Library/LaunchAgents/<label>.plist"
launchctl bootout "gui/$(id -u)/<label>" 2>/dev/null
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/<label>.plist"
launchctl print "gui/$(id -u)/<label>" | head -20     # confirm it is loaded
```

On macOS older than 10.11 (no `bootstrap`): `launchctl unload <plist>` then
`launchctl load -w <plist>`.

Run it once now, under the real launchd environment, and read the log:

```bash
launchctl kickstart -k "gui/$(id -u)/<label>"
tail -f "$HOME/Library/Logs/ai-native-assistant/<name>.log"
```

Unload (disable or remove):

```bash
launchctl bootout "gui/$(id -u)/<label>" 2>/dev/null
rm -f "$HOME/Library/LaunchAgents/<label>.plist"
```
