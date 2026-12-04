#!/usr/bin/env python3
"""UserPromptSubmit: new turn -> reset the per-turn skill list; open the gate for
prompts that invoke an existing skill directly; remind the model of R1."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _lib  # noqa: E402

data = _lib.read_input()
prompt = str(data.get("prompt") or "")
_lib.write_skills(data, [])

cfg = _lib.config_summary()
entry = cfg.get("skill", "main-assistant")
m = _lib.SKILL_PROMPT.match(prompt)
if m and _lib.skill_exists(m.group(1)):
    _lib.add_skill(data, m.group(1))
    ctx = f"[ai-native-assistant] Direct skill invocation (/{m.group(1)}): run its protocol (open-run, close-run); main-assistant is skipped for this turn."
else:
    ctx = (f"[ai-native-assistant] Route this request through Skill({entry}) before any other tool. "
           "A reply that needs no tool may be answered directly.")
_lib.emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}})
