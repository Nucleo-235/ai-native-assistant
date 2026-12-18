#!/usr/bin/env python3
"""Bookkeeping writes for the run protocol, without the model doing file surgery.

Every protocol write goes mirror-first: the line lands in ops/ and a pending
file in ops/pending/. Only the top-level run talks to the Sheet, once, at the
end of the request: `plan` groups every pending file into the fewest
connector calls, the model runs them, `done` clears what was written.

  bookkeep.py write  < batch.json   # mirror + pending for log, deliverables,
                                    # inbox, decisions, revokes, learnings
  bookkeep.py plan                  # JSON: one append per tab + the few lookups
  bookkeep.py done FILE...          # delete flushed pending files, pending_sync=false
  bookkeep.py compact [ROLE...]     # roll old learnings into ops/contexts/archive/
  bookkeep.py --self-test           # writes into a temp copy, never into ops/

Batch shape (every key optional):
{
  "log": [{"skill","task_id","trigger","model","effort","status","summary","link",
           "next","you","request","extra": {...}}],
  "deliverables": [{"deliverable_id","title","kind","link", ...}],
  "inbox": [{"source","request","target_skill","status","result_link"}],
  "decisions": [{"skill","decision","rationale_link","task_id","status"}],
  "revoke": [{"date","skill","decision","status": "revoked|archived","task_id"}],
  "learnings": [{"role","task_id","text"}]
}
Only task/agent log lines, confirmed deliverables, decisions and inbox rows
get a pending file (go to the Sheet); chat log lines and proposed deliverables
stay in the mirror. Shapes and column orders: references/sheet-io.md. Stdlib only.
"""
import glob
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))

COLS = {
    "log": ["ts", "assistant", "skill", "task_id", "trigger", "model", "effort", "status",
            "summary", "link", "pending_sync"],
    "decisions": ["date", "skill", "decision", "rationale_link", "status"],
    "inbox": ["ts", "source", "request", "target_skill", "status", "result_link"],
    "deliverables": ["deliverable_id", "title", "kind", "skill", "role", "link", "status",
                     "version", "updated", "related", "last_task_id", "confidential"],
}
LAST = {"log": "K", "decisions": "E", "inbox": "F", "deliverables": "L"}
KEY_COL = {"log": "D", "deliverables": "A"}
# What reaches the central Sheet. Everything else stays in the ops/ mirror only.
SHEET_LOG_TRIGGERS = {"task"}            # log: runs of recurring tasks and agents (the agents scorecard)
SHEET_DELIVERABLE_STATUSES = {"confirmed", "obsolete"}  # deliverables the titular confirmed (and their retirement)
PROSE_MAX = 200      # outcome sentence(s) of a log summary
SUMMARY_MAX = 450    # prose + JSON tail


def now():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def p(*parts):
    return os.path.join(ROOT, *parts)


def assistant_name():
    try:
        text = open(p("config", "assistant.yaml")).read()
    except OSError:
        return ""
    m = re.search(r'^\s*display_name:\s*"?([^"#\n]*?)"?\s*(?:#.*)?$', text, re.M)
    return m.group(1).strip() if m else ""


def session_ref():
    script = p(".claude", "skills", "close-run", "scripts", "session-ref.sh")
    try:
        out = subprocess.run(["bash", script], capture_output=True, text=True, timeout=5)
        return out.stdout.strip()
    except Exception:
        return ""


def read_jsonl(path):
    rows = []
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    rows.append({"__raw__": line})
    return rows


def write_jsonl(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        for r in rows:
            fh.write((r["__raw__"] if "__raw__" in r else json.dumps(r, ensure_ascii=False)) + "\n")


def upsert_jsonl(path, key, row):
    """Replace the line whose `key` equals row[key], else append. Returns True when it existed."""
    rows = read_jsonl(path)
    for i, r in enumerate(rows):
        if r.get(key) == row[key]:
            rows[i] = row
            write_jsonl(path, rows)
            return True
    rows.append(row)
    write_jsonl(path, rows)
    return False


def pending(task_id, tab, op, key, row, created):
    folder = p("ops", "pending")
    os.makedirs(folder, exist_ok=True)
    path, n = os.path.join(folder, "%s.%s.json" % (task_id, tab)), 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(folder, "%s.%s.%d.json" % (task_id, tab, n))
    with open(path, "w") as fh:
        json.dump({"tab": tab, "op": op, "key": key, "row": row, "created": created}, fh,
                  indent=2, ensure_ascii=False)
        fh.write("\n")
    return os.path.relpath(path, ROOT)


def split_tail(summary):
    """'prose {json}' -> (prose, dict). No valid trailing object -> (summary, {})."""
    s = (summary or "").strip()
    if s.endswith("}"):
        for i, ch in enumerate(s):
            if ch == "{":
                try:
                    obj = json.loads(s[i:])
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    return s[:i].strip(), obj
    return s, {}


def build_summary(prose, tail, warnings, tid):
    prose = re.sub(r"\s+", " ", prose).strip()
    if len(prose) > PROSE_MAX:
        warnings.append("%s: summary prose cut to %d chars" % (tid, PROSE_MAX))
        prose = prose[:PROSE_MAX - 1].rstrip() + "…"
    tail = {k: v for k, v in tail.items() if v not in (None, "", [], {})}
    text = prose + (" " + json.dumps(tail, ensure_ascii=False, separators=(",", ":")) if tail else "")
    if len(text) > SUMMARY_MAX and "next" in tail and isinstance(tail["next"], str):
        tail["next"] = tail["next"][:120]
        text = prose + " " + json.dumps(tail, ensure_ascii=False, separators=(",", ":"))
    if len(text) > SUMMARY_MAX:
        warnings.append("%s: summary over %d chars" % (tid, SUMMARY_MAX))
    return text


# ---------------------------------------------------------------- writers

def write_log(items, out, warnings):
    sess = session_ref()
    for it in items:
        ts = it.get("ts") or iso(now())
        tid = it["task_id"]
        prose, tail = split_tail(it.get("summary", ""))
        tail.update(it.get("extra") or {})
        for k in ("next", "you", "request"):
            if it.get(k) not in (None, ""):
                tail[k] = it[k]
        if tail.get("you") is False:
            tail.pop("you")
        if sess and "session" not in tail:
            tail["session"] = sess
        status = it.get("status", "ok")
        if status not in ("ok", "partial", "error"):
            warnings.append("%s: status %r -> partial" % (tid, status))
            status = "partial"
        row = {"ts": ts, "assistant": assistant_name(), "skill": it["skill"], "task_id": tid,
               "trigger": it.get("trigger", "chat"), "model": it.get("model", ""),
               "effort": it.get("effort", ""), "status": status,
               "summary": build_summary(prose, tail, warnings, tid), "link": it.get("link", ""),
               "pending_sync": True}
        if row["trigger"] not in SHEET_LOG_TRIGGERS:
            row["pending_sync"] = False       # repo-only line: no pending file, never flushed
            upsert_jsonl(p("ops", "log", ts[:7] + ".jsonl"), "task_id", row)
            out["log"].append("%s (repo only)" % tid)
            continue
        existed = upsert_jsonl(p("ops", "log", ts[:7] + ".jsonl"), "task_id", row)
        # a task_id seen before may already be in the Sheet: upsert; a new one: plain append
        op = "upsert" if existed else "append"
        for f in glob.glob(p("ops", "pending", tid + ".log*.json")):
            # one pending row per task_id, the newest wins; it keeps the older op
            # (a row never flushed is still an append)
            op = json.load(open(f)).get("op", op)
            os.remove(f)
        out["log"].append(pending(tid, "log", op, {"task_id": tid}, row, ts))


def write_deliverables(items, out, warnings):
    path = p("ops", "deliverables.jsonl")
    today = iso(now())[:10]
    for it in items:
        did = it["deliverable_id"]
        if not re.fullmatch(r"[a-z0-9-]{1,40}", did):
            warnings.append("deliverable_id %r is not [a-z0-9-]{1,40}" % did)
        old = next((r for r in read_jsonl(path) if r.get("deliverable_id") == did), None)
        row = dict(old or {})
        changed = old is None or any(it.get(k) not in (None, old.get(k)) for k in ("link", "title", "kind"))
        for k in COLS["deliverables"]:
            if k in it and it[k] is not None:
                row[k] = it[k]
        row.setdefault("status", "proposed")
        row.setdefault("related", "")
        row.setdefault("confidential", False)
        if "version" not in it:
            row["version"] = 1 if old is None else int(old.get("version") or 1) + (1 if changed or it.get("bump") else 0)
        row["updated"] = it.get("updated") or today
        row = {k: row.get(k, "") for k in COLS["deliverables"]}
        upsert_jsonl(path, "deliverable_id", row)
        if row["confidential"] is True:
            out["deliverables"].append("%s (confidential: mirror only)" % did)
            continue
        if row["status"] not in SHEET_DELIVERABLE_STATUSES:
            out["deliverables"].append("%s (%s: repo only until confirmed)" % (did, row["status"]))
            continue
        op = "upsert"  # first confirmation or a later change: the row may or may not be in the Sheet yet
        out["deliverables"].append(pending(row["last_task_id"] or "deliv-" + did, "deliverables", op,
                                           {"deliverable_id": did}, row, iso(now())))


def write_inbox(items, out, warnings):
    for it in items:
        row = {"ts": it.get("ts") or iso(now()), "source": it.get("source", "chat"),
               "request": it["request"][:600], "target_skill": it.get("target_skill", ""),
               "status": it.get("status", "open"), "result_link": it.get("result_link", "")}
        with open(p("ops", "inbox.jsonl"), "a") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        tid = it.get("task_id") or row["result_link"] or "inbox-" + row["ts"].replace(":", "")
        out["inbox"].append(pending(re.sub(r"[^A-Za-z0-9_.-]", "-", tid), "inbox", "append", {}, row, row["ts"]))


def decision_line(d):
    return "- %s · %s · %s · %s · %s" % (d["date"], d["skill"], d["status"], d["decision"], d["rationale_link"])


def write_decisions(items, out, warnings):
    path = p("ops", "decisions.md")
    text = open(path).read() if os.path.exists(path) else "# Decisions\n\n"
    text = text.replace("No decisions yet.\n", "")
    for it in items:
        d = {"date": it.get("date") or iso(now())[:10], "skill": it["skill"],
             "decision": it["decision"].replace(" · ", ", ").strip(),
             "rationale_link": it.get("rationale_link", ""), "status": it.get("status", "active")}
        text = text.rstrip("\n") + "\n" + decision_line(d) + "\n"
        out["decisions"].append(pending(it.get("task_id", "decision"), "decisions", "append", {}, d, iso(now())))
    open(path, "w").write(text)


def write_revokes(items, out, warnings):
    path = p("ops", "decisions.md")
    lines = open(path).read().split("\n")
    for it in items:
        status = it.get("status", "revoked")
        hits = []
        for i, line in enumerate(lines):
            parts = line[2:].split(" · ") if line.startswith("- ") else []
            if len(parts) >= 5 and parts[0] == it["date"] and parts[1] == it["skill"] \
                    and " · ".join(parts[3:-1]).startswith(it["decision"]):
                hits.append((i, parts))
        if len(hits) != 1:
            warnings.append("revoke %s %s: %d matches, skipped" % (it["date"], it["decision"][:40], len(hits)))
            continue
        i, parts = hits[0]
        d = {"date": parts[0], "skill": parts[1], "decision": " · ".join(parts[3:-1]),
             "rationale_link": parts[-1], "status": status}
        lines[i] = decision_line(d)
        out["decisions"].append(pending(it.get("task_id", "revoke"), "decisions", "update",
                                        {"date": d["date"], "skill": d["skill"], "decision": d["decision"]},
                                        d, iso(now())))
    open(path, "w").write("\n".join(lines))


def learnings_keep():
    """contexts.learnings_keep in config/assistant.yaml (default 20; 0 = never roll)."""
    try:
        text = open(p("config", "assistant.yaml")).read()
    except OSError:
        return 20
    m = re.search(r"^contexts:\s*\n(?:[ \t]+.*\n)*?[ \t]+learnings_keep:\s*(\d+)", text, re.M)
    return int(m.group(1)) if m else 20


def roll_learnings(path, keep):
    """Keep the newest `keep` entries of ## Learnings; append the older ones to
    ops/contexts/archive/<role>.md (oldest first). Returns how many moved."""
    if keep <= 0 or not os.path.exists(path):
        return 0
    text = open(path).read()
    if "\n## Learnings" not in text:
        return 0
    head, tail = text.split("\n## Learnings", 1)
    nxt = re.search(r"\n## ", tail)
    body, rest = (tail[:nxt.start()], tail[nxt.start():]) if nxt else (tail, "")
    entries, preamble = [], []
    for line in body.split("\n")[1:]:
        if line.startswith("- "):
            entries.append([line])
        elif entries:
            entries[-1].append(line)
        else:
            preamble.append(line)
    if len(entries) <= keep:
        return 0
    old, new = entries[:-keep], entries[-keep:]
    role = os.path.splitext(os.path.basename(path))[0]
    arch = p("ops", "contexts", "archive", role + ".md")
    os.makedirs(os.path.dirname(arch), exist_ok=True)
    if not os.path.exists(arch):
        open(arch, "w").write(
            "# Archived learnings: %s\n\nOlder entries rolled out of ops/contexts/%s.md by "
            "bookkeep.py (newest %d stay there). Grep this file for the request's keywords; "
            "never read it whole. A learning that is still a standing rule belongs in that "
            "file's Facts or Rules.\n\n" % (role, role, keep))
    with open(arch, "a") as fh:
        for e in old:
            fh.write("\n".join(e).rstrip("\n") + "\n")
    kept = "\n".join("\n".join(e).rstrip("\n") for e in new)
    pre = "\n".join(preamble).strip("\n")
    body = "\n" + (pre + "\n\n" if pre else "\n") + kept + "\n"
    open(path, "w").write(head + "\n## Learnings" + body + rest)
    return len(old)


def cmd_compact(roles):
    keep = learnings_keep()
    files = ([p("ops", "contexts", r + ".md") for r in roles] if roles
             else sorted(glob.glob(p("ops", "contexts", "*.md"))))
    moved = {os.path.relpath(f, ROOT): roll_learnings(f, keep) for f in files}
    print(json.dumps({"keep": keep, "moved": {k: v for k, v in moved.items() if v}}))


def write_learnings(items, out, warnings):
    today = iso(now())[:10]
    for it in items:
        path = p("ops", "contexts", it["role"] + ".md")
        if not os.path.exists(path):
            open(path, "w").write("updated: %s\n\n# Context: %s\n\n## Facts\n\n## Rules\n\n## Open items\n\n## Learnings\n"
                                  % (today, it["role"]))
        text = open(path).read()
        text = re.sub(r"^updated:.*$", "updated: " + today, text, count=1, flags=re.M)
        if "\n## Learnings" not in text:
            text = text.rstrip("\n") + "\n\n## Learnings\n"
        head, tail = text.split("\n## Learnings", 1)
        nxt = re.search(r"\n## ", tail)
        body, rest = (tail[:nxt.start()], tail[nxt.start():]) if nxt else (tail, "")
        body = body.rstrip("\n") + "\n- %s (%s): %s\n" % (today, it["task_id"], it["text"].strip())
        open(path, "w").write(head + "\n## Learnings" + body + rest)
        out["learnings"].append(os.path.relpath(path, ROOT))
        if roll_learnings(path, learnings_keep()):
            out.setdefault("archived", []).append(os.path.relpath(path, ROOT))


def cmd_write():
    batch = json.load(sys.stdin)
    out = {k: [] for k in ("log", "deliverables", "inbox", "decisions", "learnings")}
    warnings = []
    write_deliverables(batch.get("deliverables", []), out, warnings)
    write_learnings(batch.get("learnings", []), out, warnings)
    write_decisions(batch.get("decisions", []), out, warnings)
    write_revokes(batch.get("revoke", []), out, warnings)
    write_inbox(batch.get("inbox", []), out, warnings)
    write_log(batch.get("log", []), out, warnings)
    out["warnings"] = warnings
    print(json.dumps(out, ensure_ascii=False))


# ---------------------------------------------------------------- flush

def to_cells(tab, row):
    cells = []
    for k in COLS[tab]:
        v = row.get(k, "")
        if tab == "log" and k == "pending_sync":
            v = False
        cells.append("TRUE" if v is True else "FALSE" if v is False else v)
    return cells


def cmd_plan():
    files = sorted(glob.glob(p("ops", "pending", "*.json")),
                   key=lambda f: (json.load(open(f)).get("created", ""), f))
    plan = {}
    for f in files:
        d = json.load(open(f))
        tab = d["tab"]
        if tab not in COLS:
            continue
        t = plan.setdefault(tab, {"range": "%s!A:%s" % (tab, LAST[tab]), "append": [], "append_files": [],
                                  "lookup": None, "updates": []})
        rel = os.path.relpath(f, ROOT)
        if d["op"] == "append":
            t["append"].append(to_cells(tab, d["row"]))
            t["append_files"].append(rel)
        else:
            if d["op"] == "upsert":
                col = KEY_COL[tab]
                t["lookup"] = "%s!%s:%s" % (tab, col, col)
                keyval = d["key"].get("task_id") or d["key"].get("deliverable_id")
            else:  # update (decision revoke/archive): match on date+skill+decision
                t["lookup"] = "%s!A:C" % tab
                keyval = [d["key"]["date"], d["key"]["skill"], d["key"]["decision"]]
            t["updates"].append({"key": keyval, "row": to_cells(tab, d["row"]), "file": rel,
                                 "if_missing": "append" if d["op"] == "upsert" else "skip"})
    calls = sum((1 if t["append"] else 0) + (1 if t["updates"] else 0) + len(t["updates"]) for t in plan.values())
    print(json.dumps({"tabs": plan, "files": len(files), "max_calls": calls}, ensure_ascii=False, indent=1))


def cmd_done(files):
    for rel in files:
        f = p(rel) if not os.path.isabs(rel) else rel
        if not os.path.exists(f):
            continue
        d = json.load(open(f))
        if d.get("tab") == "log":
            row = d["row"]
            path = p("ops", "log", row["ts"][:7] + ".jsonl")
            rows = read_jsonl(path)
            for r in rows:
                if r.get("task_id") == row["task_id"]:
                    r["pending_sync"] = False
            write_jsonl(path, rows)
        os.remove(f)
    left = len(glob.glob(p("ops", "pending", "*.json")))
    print(json.dumps({"flushed": len(files), "left": left}))


def self_test():
    import shutil
    import tempfile
    global ROOT
    tmp = tempfile.mkdtemp()
    for sub in ("config", "ops/log", "ops/contexts", "ops/pending", ".claude/skills/close-run/scripts"):
        os.makedirs(os.path.join(tmp, sub), exist_ok=True)
    shutil.copy(p("config", "assistant.yaml"), os.path.join(tmp, "config"))
    open(os.path.join(tmp, "ops/decisions.md"), "w").write(
        "# Decisions\n\n- 2026-12-01 · x-skill · active · Old rule A. · link\n")
    ROOT = tmp
    batch = {"log": [{"skill": "x-skill", "task_id": "x-skill-20261218-0900-chat", "status": "ok",
                      "summary": "Chat run, repo only."},
                     {"skill": "x-skill", "task_id": "x-skill-20261218-1000-t", "status": "ok", "trigger": "task",
                      "summary": "Delivered the plan. {\"items\":2}", "next": "titular reviews",
                      "you": True, "request": "main-assistant-20261218-1000-t"}],
             "deliverables": [{"deliverable_id": "x-plan", "title": "X plan", "kind": "repo-doc",
                               "link": "data/x.md", "skill": "x-skill", "role": "x", "status": "confirmed",
                               "last_task_id": "x-skill-20261218-1000-t"}],
             "decisions": [{"skill": "x-skill", "decision": "New rule B.", "task_id": "x-skill-20261218-1000-t"}],
             "revoke": [{"date": "2026-12-01", "skill": "x-skill", "decision": "Old rule A",
                         "status": "archived", "task_id": "x-skill-20261218-1000-t"}],
             "learnings": [{"role": "x", "task_id": "x-skill-20261218-1000-t", "text": "Check Y first."}]}
    sys.stdin = __import__("io").StringIO(json.dumps(batch))
    cmd_write()
    cmd_plan()
    cmd_done([os.path.relpath(f, tmp) for f in glob.glob(os.path.join(tmp, "ops/pending/*.json"))])
    print(open(os.path.join(tmp, "ops/decisions.md")).read())
    print(open(glob.glob(os.path.join(tmp, "ops/log/*.jsonl"))[0]).read())
    ctx = os.path.join(tmp, "ops/contexts/y.md")
    open(ctx, "w").write("updated: x\n\n## Facts\n\n- fact\n\n## Learnings\n\n"
                         + "".join("- L%d\n  more %d\n" % (i, i) for i in range(25)) + "\n## After\n\nz\n")
    assert roll_learnings(ctx, 20) == 5
    kept = open(ctx).read()
    arch = open(os.path.join(tmp, "ops/contexts/archive/y.md")).read()
    assert "- L4\n  more 4" in arch and "- L5" not in arch and "- L5\n  more 5" in kept
    assert "- L4" not in kept and "## After\n\nz" in kept and "- fact" in kept
    assert roll_learnings(ctx, 20) == 0
    shutil.rmtree(tmp)
    print("self-test ok")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["write"]:
        cmd_write()
    elif a[:1] == ["plan"]:
        cmd_plan()
    elif a[:1] == ["done"]:
        cmd_done(a[1:])
    elif a[:1] == ["compact"]:
        cmd_compact(a[1:])
    elif a[:1] == ["--self-test"]:
        self_test()
    else:
        sys.exit(__doc__)
