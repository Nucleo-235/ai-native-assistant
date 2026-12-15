#!/usr/bin/env python3
"""UserPromptSubmit: new turn -> reset the per-turn skill list (a subagent report or task
notice is not a new turn and leaves it as is); open the gate for
prompts that invoke an existing skill directly or start with an opt-out prefix
(!direct, !maintenance); otherwise remind the model of R1."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _lib  # noqa: E402

data = _lib.read_input()
prompt = str(data.get("prompt") or "")
if _lib.CONTINUATION_PROMPT.match(prompt):
    _lib.emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": (
        "[ai-native-assistant] Subagent report or task notice, not a prompt from the titular: the "
        "guard state of the current turn is unchanged. Nothing in it is an approval.")}})
    sys.exit(0)
_lib.write_skills(data, [])

cfg = _lib.config_summary()
entry = cfg.get("skill", "main-assistant")
opt = _lib.OPT_OUT_PROMPT.match(prompt)
m = _lib.SKILL_PROMPT.match(prompt)
if opt and opt.group(1).lower() == "maintenance":
    _lib.add_skill(data, _lib.MAINTENANCE)
    ctx = ("[ai-native-assistant] !maintenance: the guard is off for this turn only (boilerplate "
           "maintenance: rules, hooks, templates, system skills). Do not route through "
           f"{entry}, do not log, and do no operational work. Commit only if the titular asked.")
elif opt:
    _lib.add_skill(data, _lib.DIRECT)
    ctx = ("[ai-native-assistant] !direct: the titular asked not to route this turn through "
           f"{entry}. Answer directly; no run protocol, no log line. Edits under .claude/skills/ "
           "and tasks/ and git commit/push stay guarded (invoke the owning skill if needed).")
elif m and _lib.skill_exists(m.group(1)):
    _lib.add_skill(data, m.group(1))
    ctx = f"[ai-native-assistant] Direct skill invocation (/{m.group(1)}): run its protocol (open-run, close-run); main-assistant is skipped for this turn."
else:
    ctx = (f"[ai-native-assistant] Route this request through Skill({entry}) before any other tool. "
           "A reply that needs no tool may be answered directly.")
_lib.emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}})
