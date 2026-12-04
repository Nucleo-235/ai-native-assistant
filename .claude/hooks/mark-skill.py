#!/usr/bin/env python3
"""PostToolUse(Skill): record the invoked skill for this turn."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _lib  # noqa: E402

data = _lib.read_input()
if data.get("tool_name") == "Skill":
    name = str((data.get("tool_input") or {}).get("skill") or "").strip().lstrip("/")
    # plugin skills arrive as plugin:skill; keep the last segment for the gate
    name = name.split(":")[-1]
    _lib.add_skill(data, name)
