#!/usr/bin/env python3
"""PostToolUse(AskUserQuestion): when the titular answers "Approve" to a question
carrying [gate:<task_id>], record a short-lived approval token for this session.
Only a real titular answer creates a token: subagents cannot call AskUserQuestion,
and the guard denies any write to the token file."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _lib  # noqa: E402

data = _lib.read_input()
if data.get("tool_name") != "AskUserQuestion":
    sys.exit(0)
questions = (data.get("tool_input") or {}).get("questions") or []
resp = data.get("tool_response")
answers = {}
if isinstance(resp, dict):
    answers = resp.get("answers") or (resp.get("data") or {}).get("answers") or {}
    resp_text = json.dumps(resp, ensure_ascii=False)
else:
    resp_text = str(resp or "")
for q in questions:
    text = str(q.get("question") or "")
    m = _lib.GATE_MARK.search(text)
    if not m:
        continue
    ans = answers.get(text) if isinstance(answers, dict) else None
    if ans is None:
        # text form: "<question>"="<answer>"
        mm = re.search(re.escape(text) + r'\\?"\s*=\s*\\?"([^"\\]*)', resp_text)
        ans = mm.group(1) if mm else ""
    if isinstance(ans, list):
        ans = ans[0] if len(ans) == 1 else ""
    if _lib.APPROVE_ANSWER.match(str(ans)):
        _lib.add_approval(data, m.group(1))
