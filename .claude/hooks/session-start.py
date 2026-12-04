#!/usr/bin/env python3
"""SessionStart: reset the guard on a fresh session and inject the config summary."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _lib  # noqa: E402

data = _lib.read_input()
if data.get("source") in ("startup", "clear"):
    _lib.write_skills(data, [])

cfg = _lib.config_summary()
name = cfg.get("display_name", "the assistant")
entry = cfg.get("skill", "main-assistant")
lines = [
    f"[ai-native-assistant] Assistant: {name}. Entry skill: /{entry}. Prefix: {cfg.get('prefix', '?')}. "
    f"Reply language: {cfg.get('language', 'en')}. Sheet: {cfg.get('spreadsheet_id', 'unset')}.",
    f"R1/R2: every request starts with Skill({entry}); no tool runs outside a skill. "
    "The guard hook denies other tools until a skill has been invoked this turn.",
]
if _lib.guard_off():
    lines.append("ASSISTANT_GUARD=off: guard disabled for boilerplate maintenance.")
_lib.emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "\n".join(lines)}})
