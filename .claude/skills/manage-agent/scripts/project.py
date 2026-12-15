#!/usr/bin/env python3
"""Project the agents and their scorecard (R11, .claude/rules/agents.md).

  project.py             write ops/agents.yaml, print a one-line confirmation
  project.py --json      also print {"header": [...], "rows": [[...], ...]} (strings) for the Sheet tab
  project.py --dry-run   write nothing

Python 3 stdlib only.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _agents  # noqa: E402

HEADER = ["name", "skill", "mode", "trigger", "runner", "status", "plan", "last_run",
          "runs_30d", "ok_30d", "review_open", "flag"]


def trigger_cell(d):
    t = d.get("trigger") or {}
    detail = t.get("schedule") or t.get("source") or ""
    return ("%s %s" % (t.get("type", "?"), detail)).strip()


def build():
    rows = _agents.load_log()
    inbox = _agents.load_inbox()
    out = []
    for d in _agents.load_agents():
        s = _agents.stats(d, rows, inbox)
        out.append({
            "name": d.get("name"), "skill": d.get("skill"), "mode": d.get("mode"),
            "trigger": trigger_cell(d), "runner": d.get("runner"), "status": d.get("status"),
            "plan": d.get("chosen_plan"), "last_run": s["last_run"], "runs_30d": s["runs_30d"],
            "ok_30d": s["ok_30d"], "review_open": s["review_open"], "flag": s["flag"],
        })
    return out


def yaml_str(v, always=False):
    v = "" if v is None else str(v)
    if not always and re.match(r"^[A-Za-z0-9_.-]+$", v):
        return v
    return json.dumps(v)


def render(agents, generated):
    lines = ["generated: " + generated]
    if not agents:
        lines.append("agents: []")
    else:
        lines.append("agents:")
        for a in agents:
            cells = []
            for k in HEADER:
                v = a[k]
                if k in ("runs_30d", "ok_30d", "review_open"):
                    cells.append("%s: %d" % (k, v))
                else:
                    cells.append("%s: %s" % (k, yaml_str(v, always=k in ("trigger", "last_run", "flag"))))
            lines.append("  - {" + ", ".join(cells) + "}")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="also print the header and rows as JSON")
    ap.add_argument("--dry-run", action="store_true", help="write nothing")
    args = ap.parse_args()

    agents = build()
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path = os.path.join(_agents.repo_root(), "ops", "agents.yaml")
    if args.dry_run:
        print("dry-run: ops/agents.yaml not written (%d agent(s))" % len(agents))
    else:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(render(agents, generated))
        print("wrote ops/agents.yaml (%d agent(s))" % len(agents))
    if args.json:
        print(json.dumps({"header": HEADER, "rows": [["" if a[k] is None else str(a[k]) for k in HEADER] for a in agents]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
