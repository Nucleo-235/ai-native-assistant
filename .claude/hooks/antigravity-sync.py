#!/usr/bin/env python3
"""Keep the Antigravity view (AGENTS.md, .agents/) in step with its sources, without anyone
having to remember scripts/sync-antigravity.py.

- SessionStart: regenerate (covers edits made outside Claude Code, a pull, a merge).
- PostToolUse(Write|Edit|MultiEdit|Bash): regenerate when a source was touched
  (CLAUDE.md, .claude/rules/, templates/antigravity/adapter.md).
- PostToolUse(Write|Edit|MultiEdit) on a .claude/skills/*/SKILL.md: check its
  description against .claude/rules/skills.md (§ Description) and report a problem.
- PreToolUse(Bash) on `git commit` in this repository: regenerate and stage the
  generated files, so every commit carries an up-to-date Antigravity view.

Never blocks: any failure is ignored (the session-start run repairs it next time)."""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _lib  # noqa: E402

SCRIPT = "scripts/sync-antigravity.py"
GENERATED = ["AGENTS.md", ".agents"]
SOURCE_PATH = re.compile(r"(^|/)(CLAUDE\.md|\.claude/rules/[^/]+\.md|templates/antigravity/adapter\.md)$")
SKILL_FILE = re.compile(r"(^|/)\.claude/skills/[^/]+/SKILL\.md$")
SOURCE_IN_CMD = re.compile(r"CLAUDE\.md|\.claude/rules|templates/antigravity")


def sync(top):
    """Run the generator in repository `top`; return its 'Updated: ...' line or ''."""
    script = os.path.join(top, SCRIPT)
    if not os.path.isfile(script):
        return ""
    try:
        out = subprocess.run([sys.executable, script], capture_output=True, text=True, timeout=20)
    except Exception:
        return ""
    line = out.stdout.strip()
    return line if out.returncode == 0 and line.startswith("Updated:") else ""


def touched_source(data):
    inp = data.get("tool_input") or {}
    if data.get("tool_name") == "Bash":
        return bool(SOURCE_IN_CMD.search(str(inp.get("command") or "")))
    path = str(inp.get("file_path") or inp.get("notebook_path") or "")
    return bool(path) and bool(SOURCE_PATH.search(path.replace(os.sep, "/")))


def skill_problems(top, path):
    """Return the description problems of one SKILL.md, or ''."""
    script = os.path.join(top, SCRIPT)
    if not os.path.isfile(script):
        return ""
    try:
        out = subprocess.run([sys.executable, script, "--skills", path],
                             capture_output=True, text=True, timeout=20)
    except Exception:
        return ""
    return " ".join(ln for ln in out.stdout.splitlines() if ln.startswith(("ERROR", "warn")))


def context(event, text):
    _lib.emit({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}})


def main():
    data = _lib.read_input()
    event = data.get("hook_event_name") or ""
    top = _lib.project_dir()

    if event == "SessionStart":
        done = sync(top)
        if done:
            context(event, f"[ai-native-assistant] Antigravity view regenerated ({done[9:]}). "
                           "Commit it with the next maintenance change.")
        return

    if event == "PostToolUse":
        path = str((data.get("tool_input") or {}).get("file_path") or "")
        if data.get("tool_name") != "Bash" and SKILL_FILE.search(path.replace(os.sep, "/")):
            problems = skill_problems(top, path)
            if problems:
                context(event, f"[ai-native-assistant] {problems}. Shorten the description per "
                               ".claude/rules/skills.md § Description (max 1024 chars, target 600, "
                               "triggers in the first 200).")
            return
        if touched_source(data):
            done = sync(top)
            if done:
                context(event, f"[ai-native-assistant] Antigravity view regenerated ({done[9:]}); "
                               "it is staged automatically at the next git commit.")
        return

    if event == "PreToolUse" and data.get("tool_name") == "Bash":
        cmd = str((data.get("tool_input") or {}).get("command") or "")
        cwd = data.get("cwd") or top
        for sub, _args, gdir in _lib.git_invocations(cmd, cwd):
            if sub != "commit" or not _lib.is_assistant_repo(gdir):
                continue
            repo = _lib.repo_top(gdir) or top
            sync(repo)
            try:
                subprocess.run(["git", "-C", repo, "add", "--", *GENERATED],
                               capture_output=True, text=True, timeout=10)
            except Exception:
                pass
            return


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
