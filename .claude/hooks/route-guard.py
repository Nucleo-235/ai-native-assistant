#!/usr/bin/env python3
"""PreToolUse: deny any tool until a skill has been invoked this turn (R1/R2);
deny edits to skills/tasks unless manage-skill/manage-task is running (R6/R7).
A turn opened with !direct skips the first check; !maintenance skips all of them."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _lib  # noqa: E402

ALWAYS_ALLOWED = {"Skill", "AskUserQuestion", "ExitPlanMode", "EnterPlanMode", "TodoWrite", "TodoRead",
                  "TaskCreate", "TaskUpdate", "TaskList", "TaskGet", "ToolSearch"}
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
PROTECTED = {"manage-skill": [".claude/skills/"], "manage-task": ["tasks/", ".github/workflows/task-"]}


def deny(reason):
    _lib.emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                      "permissionDecisionReason": reason}})
    sys.exit(0)


data = _lib.read_input()
tool = str(data.get("tool_name") or "")
if _lib.guard_off() or tool in ALWAYS_ALLOWED or tool.startswith("mcp__ccd_") or tool.startswith("mcp__ccd-"):
    sys.exit(0)

skills = _lib.read_skills(data)
if _lib.MAINTENANCE in skills:
    sys.exit(0)
cfg = _lib.config_summary()
entry = cfg.get("skill", "main-assistant")
if not skills:
    deny(f"[ai-native-assistant] R1/R2: no skill is running this turn. Invoke Skill({entry}) "
         f"(or the specific skill) first, or ask the titular to start the prompt with !direct "
         f"(no routing) or !maintenance (boilerplate maintenance).")

if tool in EDIT_TOOLS:
    target = str((data.get("tool_input") or {}).get("file_path") or (data.get("tool_input") or {}).get("path") or "")
    root = _lib.project_dir().rstrip("/") + "/"
    rel = target[len(root):] if target.startswith(root) else target.lstrip("./")
    for owner, prefixes in PROTECTED.items():
        if any(rel.startswith(p) for p in prefixes) and owner not in skills:
            deny(f"[ai-native-assistant] Only /{owner} may change {rel}. Invoke it first.")

if tool == "Bash":
    cmd = str((data.get("tool_input") or {}).get("command") or "")
    if ("git commit" in cmd or "git push" in cmd) and not any(s in skills for s in ("close-run", "manage-skill", "manage-task", "sync-mirror", "setup-assistant")):
        deny("[ai-native-assistant] R9: commits and pushes happen only inside close-run, manage-skill, manage-task, sync-mirror or setup-assistant.")
sys.exit(0)
