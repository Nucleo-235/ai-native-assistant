#!/usr/bin/env python3
"""Weekly summary of the assistant's work, from the ops/ mirror only (no model, no Sheet).

  digest.py [--days 7] [--until YYYY-MM-DD] [--format md|json] [--out PATH]

Sections: delivered, waiting on you, stuck, decided, key deliverables, numbers.
Reads ops/log/*.jsonl, ops/inbox.jsonl, ops/decisions.md, ops/deliverables.jsonl
and ops/skills.yaml (skill -> role). Older log lines (one per worker plus a
main-assistant wrapper) are folded the same way as the current one-line-per-skill
format: wrapper lines that delegated work are skipped. Stdlib only.
"""
import argparse
import glob
import json
import os
import re
from collections import Counter, OrderedDict
from datetime import datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
ROUTING = {"main-assistant", "process-inbox"}
QUIET = {"sync-mirror", "open-run", "close-run"}  # bookkeeping: counted, not listed


def ts_of(s):
    try:
        return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        try:
            return datetime.strptime(s[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None


def jsonl(path):
    out = []
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    pass
    return out


def split_tail(summary):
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


def roles():
    m = {}
    path = os.path.join(ROOT, "ops", "skills.yaml")
    if os.path.exists(path):
        name = None
        for line in open(path):
            a = re.match(r"\s*-?\s*name:\s*['\"]?([\w-]+)", line)
            if a:
                name = a.group(1)
            b = re.match(r"\s*role:\s*['\"]?([\w-]*)", line)
            if b and name:
                m[name] = b.group(1) or name
    return m


def build(days, until):
    end = until + timedelta(days=1)
    start = end - timedelta(days=days)
    role_of = roles()

    # log: newest line per task_id wins
    rows = OrderedDict()
    for f in sorted(glob.glob(os.path.join(ROOT, "ops", "log", "*.jsonl"))):
        for r in jsonl(f):
            t = ts_of(r.get("ts"))
            if t and start <= t < end and r.get("task_id"):
                rows[r["task_id"]] = r
    lines, request_of = [], {}
    for r in rows.values():  # old format: the wrapper names the request of each worker line
        _, tail = split_tail(r.get("summary"))
        for tid in tail.get("delegated") or []:
            request_of[tid] = r["task_id"]
    for r in rows.values():
        prose, tail = split_tail(r.get("summary"))
        if r.get("skill") in ROUTING and (tail.get("delegated") or r.get("skill") == "process-inbox"):
            continue  # wrapper of delegated work (old format) or inbox batch
        tail.setdefault("request", request_of.get(r["task_id"], ""))
        lines.append({"ts": r["ts"], "skill": r.get("skill", ""), "role": role_of.get(r.get("skill"), r.get("skill", "")),
                      "task_id": r["task_id"], "status": r.get("status", ""), "outcome": prose,
                      "next": tail.get("next", ""), "you": tail.get("you") is True, "link": r.get("link", ""),
                      "request": tail.get("request", ""), "trigger": r.get("trigger", "")})

    # one entry per skill per request: the newest line speaks for the fan-out
    folded = OrderedDict()
    for l in lines:
        key = (l["request"] or l["task_id"], l["skill"])
        n = folded[key]["parts"] + 1 if key in folded else 1
        folded.pop(key, None)
        l["parts"] = n
        folded[key] = l
    lines = list(folded.values())
    listed = [l for l in lines if l["skill"] not in QUIET]

    delivered = [l for l in listed if l["status"] == "ok" and not l["you"]]
    waiting = [l for l in listed if l["you"]]
    stuck = [l for l in listed if l["status"] == "error" or (l["status"] == "partial" and not l["you"])]

    inbox = jsonl(os.path.join(ROOT, "ops", "inbox.jsonl"))
    inbox_wait = [i for i in inbox if i.get("status") in ("manual", "open")]
    candidates = [i for i in inbox if i.get("status") == "candidate"]

    decided = []
    dpath = os.path.join(ROOT, "ops", "decisions.md")
    if os.path.exists(dpath):
        for line in open(dpath):
            if not line.startswith("- "):
                continue
            parts = line[2:].rstrip("\n").split(" · ")
            if len(parts) >= 5:
                t = ts_of(parts[0])
                if t and start <= t < end and parts[2] == "active":
                    decided.append({"date": parts[0], "skill": parts[1], "decision": " · ".join(parts[3:-1]),
                                    "link": parts[-1]})

    deliverables = []
    for d in jsonl(os.path.join(ROOT, "ops", "deliverables.jsonl")):
        t = ts_of(d.get("updated"))
        if t and start <= t < end:
            deliverables.append({"id": d.get("deliverable_id"), "status": d.get("status"),
                                 "title": "(confidential)" if d.get("confidential") is True else d.get("title"),
                                 "link": "" if d.get("confidential") is True else d.get("link"),
                                 "version": d.get("version")})

    requests = {l["request"] or l["task_id"] for l in lines}
    return {
        "period": {"from": start.strftime("%Y-%m-%d"), "to": until.strftime("%Y-%m-%d")},
        "numbers": {"requests": len(requests), "skill_lines": len(lines),
                    "ok": sum(l["status"] == "ok" for l in lines),
                    "by_role": Counter(l["role"] for l in lines).most_common(8),
                    "tasks": sum(l["trigger"] == "task" for l in lines)},
        "delivered": delivered, "waiting_on_you": waiting, "stuck": stuck,
        "inbox_waiting": [{"ts": i.get("ts"), "status": i.get("status"), "request": (i.get("request") or "")[:160]}
                          for i in inbox_wait],
        "proposals_open": len(candidates),
        "decided": decided, "deliverables": deliverables,
    }


def md(d):
    def item(l):
        link = " ([link](%s))" % l["link"] if l["link"].startswith("http") else (" (`%s`)" % l["link"] if l["link"] else "")
        nxt = " Next: %s." % l["next"].rstrip(".") if l["next"] else ""
        parts = " (%d runs)" % l["parts"] if l.get("parts", 1) > 1 else ""
        return "- **%s**: %s%s%s%s" % (l["role"], l["outcome"] or l["task_id"], parts, nxt, link)

    n = d["numbers"]
    out = ["# Weekly summary %s to %s" % (d["period"]["from"], d["period"]["to"]), "",
           "%d requests, %d skill runs (%d ok, %d from tasks). Most active: %s." % (
               n["requests"], n["skill_lines"], n["ok"], n["tasks"],
               ", ".join("%s %d" % rc for rc in n["by_role"][:4]) or "none"), ""]
    out += ["## Waiting on you", ""]
    if d["waiting_on_you"] or d["inbox_waiting"] or d["proposals_open"]:
        out += [item(l) for l in d["waiting_on_you"]]
        out += ["- inbox (%s): %s" % (i["status"], i["request"]) for i in d["inbox_waiting"]]
        if d["proposals_open"]:
            out.append("- %d skill improvement proposal(s) open for /manage-skill" % d["proposals_open"])
    else:
        out.append("Nothing.")
    out += ["", "## Stuck", ""] + ([item(l) for l in d["stuck"]] or ["Nothing."])
    out += ["", "## Delivered", ""] + ([item(l) for l in d["delivered"]] or ["Nothing."])
    out += ["", "## Decided", ""] + (["- %s, %s: %s" % (x["date"], x["skill"], x["decision"]) for x in d["decided"]] or ["No new decisions."])
    out += ["", "## Key deliverables changed", ""] + (
        ["- `%s` v%s (%s): %s%s" % (x["id"], x["version"], x["status"], x["title"],
                                     " ([link](%s))" % x["link"] if (x["link"] or "").startswith("http") else "")
         for x in d["deliverables"]] or ["None."])
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--until", help="last day included, YYYY-MM-DD (default today UTC)")
    ap.add_argument("--format", choices=["md", "json"], default="md")
    ap.add_argument("--out")
    a = ap.parse_args()
    until = ts_of(a.until) if a.until else datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    data = build(a.days, until)
    text = md(data) if a.format == "md" else json.dumps(data, ensure_ascii=False, indent=1)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        open(a.out, "w").write(text)
        print(json.dumps({"written": a.out, "requests": data["numbers"]["requests"],
                          "waiting_on_you": len(data["waiting_on_you"]) + len(data["inbox_waiting"]),
                          "stuck": len(data["stuck"])}))
    else:
        print(text)
