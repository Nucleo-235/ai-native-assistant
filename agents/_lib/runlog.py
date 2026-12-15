#!/usr/bin/env python3
"""Shared run-log helper for agent scripts (R11, .claude/rules/agents.md).

Mirror-first, same shapes as .claude/skills/close-run/references/sheet-io.md:
  log_run()      -> ops/log/<YYYY-MM>.jsonl line + ops/pending/<task_id>.log.json
  inbox_manual() -> ops/inbox.jsonl line + ops/pending/<task_id>.inbox.json
The next connected open-run or sync-mirror flushes ops/pending/ to the Sheet.
In dry-run both functions print the row and write nothing. Stdlib only.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _assistant():
    try:
        text = open(os.path.join(ROOT, "config", "assistant.yaml")).read()
    except OSError:
        return ""
    m = re.search(r'^\s*display_name:\s*"?([^"#\n]*?)"?\s*(?:#.*)?$', text, re.M)
    return m.group(1).strip() if m else ""


def _append(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def _pending(task_id, tab, op, key, row, created):
    """Write ops/pending/<task_id>.<tab>[.<n>].json; never overwrite an existing file."""
    folder = os.path.join(ROOT, "ops", "pending")
    os.makedirs(folder, exist_ok=True)
    path, n = os.path.join(folder, "%s.%s.json" % (task_id, tab)), 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(folder, "%s.%s.%d.json" % (task_id, tab, n))
    with open(path, "w") as fh:
        json.dump({"tab": tab, "op": op, "key": key, "row": row, "created": created}, fh, indent=2)
        fh.write("\n")


def _with_agent(summary, agent, items):
    """End the summary with {"agent": ..., "items": n}; merge into a trailing JSON object if there is one."""
    tail = {"agent": agent}
    if items is not None:
        tail["items"] = int(items)
    s = (summary or "").rstrip()
    end = s.rfind("}")
    if end == len(s) - 1 and end >= 0:
        for i, ch in enumerate(s):
            if ch == "{":
                try:
                    obj = json.loads(s[i:])
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    obj.update(tail)
                    return (s[:i] + json.dumps(obj, ensure_ascii=False, separators=(",", ":"))).strip()
    return (s + " " + json.dumps(tail, separators=(",", ":"))).strip()


def log_run(skill, task_id=None, status="ok", summary="", link="", agent=None, items=None, dry_run=False):
    """Write exactly one log line for a run that did work. Returns the row.

    With agent, the summary ends with {"agent":"<name>","items":<n>} (items omitted when None).
    """
    if agent:
        summary = _with_agent(summary, agent, items)
    now = _now()
    task_id = task_id or "%s-%s-%s" % (skill, now.strftime("%Y%m%d-%H%M"), agent or "run")
    row = {"ts": _iso(now), "assistant": _assistant(), "skill": skill, "task_id": task_id,
           "trigger": "task", "model": "none", "effort": "none", "status": status,
           "summary": summary, "link": link, "pending_sync": True}
    if dry_run:
        print("[dry-run] log row: " + json.dumps(row, ensure_ascii=False))
        return row
    _append(os.path.join(ROOT, "ops", "log", now.strftime("%Y-%m") + ".jsonl"), row)
    _pending(task_id, "log", "upsert", {"task_id": task_id}, row, row["ts"])
    return row


def inbox_manual(request, target_skill, source="task", dry_run=False):
    """Queue an action that needs the titular (approval level) as an inbox row, status=manual."""
    now = _now()
    row = {"ts": _iso(now), "source": source, "request": request, "target_skill": target_skill,
           "status": "manual", "result_link": ""}
    if dry_run:
        print("[dry-run] inbox row: " + json.dumps(row, ensure_ascii=False))
        return row
    _append(os.path.join(ROOT, "ops", "inbox.jsonl"), row)
    tid = "inbox-%s-%s" % (now.strftime("%Y%m%d-%H%M%S"), re.sub(r"[^a-z0-9]+", "-", target_skill.lower()).strip("-"))
    _pending(tid, "inbox", "append", {}, row, row["ts"])
    return row


if __name__ == "__main__":
    if "--dry-run" not in sys.argv:
        sys.exit("usage: runlog.py --dry-run   (self-test; writes nothing)")
    log_run("exec-example-skill", agent="selftest", summary="self-test", items=2, dry_run=True)
    inbox_manual("Self-test: nothing to approve.", "exec-example-skill", dry_run=True)
    print("ok")
