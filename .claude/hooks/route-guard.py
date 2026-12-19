#!/usr/bin/env python3
"""PreToolUse: deny any tool until a skill has been invoked this turn (R1/R2);
deny edits to skills/tasks/agents unless manage-skill/manage-task/manage-agent is running (R6/R7/R11);
limit git commit/push (R9: in the assistant repo only protocol skills (incl. manage-agent) and R10 checkpoints
on a non-ops branch; in code repos a running skill with a fresh titular approval, never
on a protected branch, never forced).
A turn opened with !direct skips the first check; !maintenance skips all of them.
Calls made inside a subagent (a worker delegated by a running skill) pass the
first check even when a new titular prompt has reset the turn state."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _lib  # noqa: E402

ALWAYS_ALLOWED = {"Skill", "AskUserQuestion", "ExitPlanMode", "EnterPlanMode", "TodoWrite", "TodoRead",
                  "TaskCreate", "TaskUpdate", "TaskList", "TaskGet", "ToolSearch", "SubagentHandback"}
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
PROTECTED = {"manage-skill": [".claude/skills/"], "manage-task": ["tasks/", ".github/workflows/task-"],
             "manage-agent": ["agents/"]}
GIT_OWNERS = ("close-run", "manage-skill", "manage-task", "manage-agent", "sync-mirror", "setup-assistant",
              "sync-antigravity")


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
    running = bool(real_skills) or in_subagent
    code_cfg = guard.get("code_repo_git") or {}
    for sub, args, gdir in _lib.git_invocations(cmd, data.get("cwd") or _lib.project_dir()):
        if sub not in ("commit", "push"):
            continue
        branch = _lib.repo_branch(gdir)
        if _lib.is_assistant_repo(gdir):
            # R9 in the assistant's own repository: protocol skills, or R10 checkpoints.
            if any(s in skills for s in GIT_OWNERS):
                continue
            ops_branch = cfg.get("ops_branch", "main")
            checkpoints = cfg.get("checkpoint_commits", "false").lower() == "true"
            on_work_branch = branch not in ("", "HEAD", ops_branch)
            bad_push = sub == "push" and _lib.push_problems(args, branch, [ops_branch])
            if not (checkpoints and running and on_work_branch and not bad_push):
                deny(f"[ai-native-assistant] R9/R10: in the assistant repository, on "
                     f"'{branch or 'detached HEAD'}', commits and pushes happen only inside close-run, "
                     f"manage-skill, manage-task, manage-agent, sync-mirror, setup-assistant or sync-antigravity. Checkpoint commits are "
                     f"allowed from a running skill on a branch other than '{ops_branch}', never pushed to "
                     f"'{ops_branch}' or forced.")
            continue
        # R9 in a code repository (any other repo): a running skill may commit and push a work
        # branch once the titular approved it ([gate:<task_id>]); protected branches never.
        top = _lib.repo_top(gdir) or gdir
        if not code_cfg.get("enabled", True):
            deny(f"[ai-native-assistant] R9: git commit/push in code repositories is disabled "
                 f"(config/guard.json code_repo_git.enabled). Hand the commands to the titular.")
        roots = [os.path.realpath(os.path.expanduser(r)) for r in code_cfg.get("allowed_roots") or []]
        if roots and not any(os.path.realpath(top) == r or os.path.realpath(top).startswith(r + "/")
                             for r in roots):
            deny(f"[ai-native-assistant] R9: {top} is not under code_repo_git.allowed_roots in "
                 f"config/guard.json.")
        if not running:
            deny(f"[ai-native-assistant] R9: git {sub} in {top} needs a running skill.")
        if code_cfg.get("require_approval", True) and not approvals:
            deny(f"[ai-native-assistant] R9/R10: git {sub} in code repository {top} needs the titular's "
                 f"approval. Prepare it and return it in pending_approvals; main-assistant asks with a "
                 f"[gate:<task_id>] question, then re-delegates.")
        protected_branches = code_cfg.get("protected_branches") or ["main", "master"]
        if branch in ("", "HEAD") or branch in protected_branches:
            deny(f"[ai-native-assistant] R9: git {sub} in {top} on '{branch or 'detached HEAD'}' is not "
                 f"allowed; work on a branch other than {', '.join(protected_branches)}.")
        problems = _lib.push_problems(args, branch, protected_branches) if sub == "push" else []
        if problems:
            deny(f"[ai-native-assistant] R9: this push in {top} is not allowed ({'; '.join(problems)}).")
sys.exit(0)
