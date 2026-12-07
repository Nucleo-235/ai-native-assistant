#!/usr/bin/env python3
"""PreToolUse: deny any tool until a skill has been invoked this turn (R1/R2);
deny edits to skills/tasks unless manage-skill/manage-task is running (R6/R7);
limit git commit/push (R9, R10 checkpoint commits on a non-ops branch).
A turn opened with !direct skips the first check; !maintenance skips all of them.
Calls made inside a subagent (a worker delegated by a running skill) pass the
first check even when a new titular prompt has reset the turn state."""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _lib  # noqa: E402

ALWAYS_ALLOWED = {"Skill", "AskUserQuestion", "ExitPlanMode", "EnterPlanMode", "TodoWrite", "TodoRead",
                  "TaskCreate", "TaskUpdate", "TaskList", "TaskGet", "ToolSearch", "SubagentHandback"}
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
PROTECTED = {"manage-skill": [".claude/skills/"], "manage-task": ["tasks/", ".github/workflows/task-"]}
GIT_OWNERS = ("close-run", "manage-skill", "manage-task", "sync-mirror", "setup-assistant")


def deny(reason):
    _lib.emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                      "permissionDecisionReason": reason}})
    sys.exit(0)


def current_branch():
    try:
        out = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=_lib.project_dir(),
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def pushes_to(cmd, branch):
    """True if a git push command names `branch` as a destination."""
    for seg in re.split(r"&&|\|\||;", cmd):
        if "git push" not in seg:
            continue
        for tok in seg.split("git push", 1)[1].split():
            dest = tok.split(":", 1)[-1]
            if dest in (branch, "refs/heads/" + branch):
                return True
    return False


data = _lib.read_input()
tool = str(data.get("tool_name") or "")
if _lib.guard_off() or tool in ALWAYS_ALLOWED or tool.startswith("mcp__ccd_") or tool.startswith("mcp__ccd-"):
    sys.exit(0)

skills = _lib.read_skills(data)
if _lib.MAINTENANCE in skills:
    sys.exit(0)
in_subagent = bool(data.get("agent_id") or data.get("agent_type"))
cfg = _lib.config_summary()
entry = cfg.get("skill", "main-assistant")
real_skills = [s for s in skills if not s.startswith("#")]
if not skills and not in_subagent:
    deny(f"[ai-native-assistant] R1/R2: no skill is running this turn. Invoke Skill({entry}) "
         f"(or the specific skill) first, or ask the titular to start the prompt with !direct "
         f"(no routing) or !maintenance (boilerplate maintenance).")

guard = _lib.load_guard()
tin = data.get("tool_input") or {}
root = _lib.project_dir().rstrip("/") + "/"


def rel_path(p):
    p = str(p or "")
    return p[len(root):] if p.startswith(root) else p.lstrip("./")


# R10: nobody but the hooks writes the guard's state (approval tokens, skill list).
blob = json.dumps(tin)
touches_state = (".approvals" in blob or _lib.STATE_DIR in blob
                 or re.search(r"ai-native-assistant/[^\s\"']*\.state", blob))
if tool not in ("Read", "Grep", "Glob") and touches_state:
    deny("[ai-native-assistant] R10: the guard's state files are written only by its hooks.")

# R10: the guard protects itself and the boilerplate (only !maintenance changes it).
protected = guard.get("protected_paths") or []
owners = guard.get("protected_path_owners") or {}


def protected_hit(rel):
    if not any(rel == p or rel.startswith(p) for p in protected):
        return False
    allowed = owners.get(rel) or []
    return not any(s in skills for s in allowed)


if tool in EDIT_TOOLS:
    rel = rel_path(tin.get("file_path") or tin.get("path") or tin.get("notebook_path"))
    if protected_hit(rel):
        deny(f"[ai-native-assistant] R10: {rel} is boilerplate; it changes only in a turn the titular "
             f"starts with !maintenance.")

if tool == "Bash":
    hit = _lib.bash_write_targets(str(tin.get("command") or ""), protected)
    if hit:
        deny(f"[ai-native-assistant] R10: this command may change {hit} (boilerplate); only a "
             f"!maintenance turn may.")

# R10: approval-level tools need a fresh titular approval token.
approvals = _lib.active_approvals(data, guard.get("approval_ttl_minutes", 30))
if _lib.matches(tool, guard.get("approval_tools")) and not approvals:
    deny(f"[ai-native-assistant] R10: {tool} is an approval-level action. Prepare it and return it in "
         f"pending_approvals; main-assistant asks the titular with a [gate:<task_id>] question.")

# R10: Sheet writes only to the central Sheet and Sheets declared by skills, unless approved.
if _lib.matches(tool, guard.get("sheet_write_tools")):
    sid = str(tin.get("spreadsheetId") or tin.get("spreadsheet_id") or "")
    if sid not in _lib.allowed_sheets() and not approvals:
        deny(f"[ai-native-assistant] R10: Sheet {sid or '?'} is not the central Sheet nor declared by a "
             f"skill. Ask the titular ([gate:<task_id>]) or declare it in the skill's data-schema.yaml.")

if tool in EDIT_TOOLS:
    target = str((data.get("tool_input") or {}).get("file_path") or (data.get("tool_input") or {}).get("path") or "")
    root = _lib.project_dir().rstrip("/") + "/"
    rel = target[len(root):] if target.startswith(root) else target.lstrip("./")
    for owner, prefixes in PROTECTED.items():
        if any(rel.startswith(p) for p in prefixes) and owner not in skills:
            deny(f"[ai-native-assistant] Only /{owner} may change {rel}. Invoke it first.")

if tool == "Bash":
    cmd = str((data.get("tool_input") or {}).get("command") or "")
    if ("git commit" in cmd or "git push" in cmd) and not any(s in skills for s in GIT_OWNERS):
        ops_branch = cfg.get("ops_branch", "main")
        branch = current_branch()
        checkpoints = cfg.get("checkpoint_commits", "false").lower() == "true"
        running = bool(real_skills) or in_subagent
        on_work_branch = branch not in ("", "HEAD", ops_branch)
        forced = re.search(r"git push\b[^;&|]*(\s--force\b|\s-f\b|\s--force-with-lease\b|\s\+)", cmd)
        if not (checkpoints and running and on_work_branch and not pushes_to(cmd, ops_branch) and not forced):
            deny(f"[ai-native-assistant] R9/R10: on '{branch or 'detached HEAD'}' commits and pushes happen only "
                 f"inside close-run, manage-skill, manage-task, sync-mirror or setup-assistant. Checkpoint "
                 f"commits are allowed from a running skill on a branch other than '{ops_branch}', "
                 f"never pushed to '{ops_branch}' or forced.")
sys.exit(0)
