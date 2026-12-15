#!/usr/bin/env python3
"""Entrypoint of the agent {{name}} (mode: {{mode}}, skill: {{skill}}).

Copied by scaffold.py from templates/agents/run.py; the agent-builder fills in
the TODOs below. Rules: .claude/rules/agents.md (§ Modes).

  python3 agents/{{name}}/scripts/run.py [--dry-run]

--dry-run reads and computes but writes nothing outside stdout.
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "agents", "_lib"))
import runlog  # noqa: E402

NAME = "{{name}}"
SKILL = "{{skill}}"
MODE = "{{mode}}"
STATE = os.path.join(ROOT, "data", "agents", NAME, "state.json")


def load_state():
    """Watermark: what was already seen. Keep it small (ids, a timestamp), no content."""
    try:
        with open(STATE) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_state(state):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w") as fh:
        json.dump(state, fh, indent=2)
        fh.write("\n")


def require_env(*names):
    """Credentials come from the environment, never from files. Missing: say which and stop."""
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        print("missing environment variable(s): " + ", ".join(missing))
        sys.exit(0 if ARGS.dry_run else 2)


def collect(state):
    """TODO (builder): return the new items since the watermark, as a list. Update `state` in place."""
    return []


def process(items, dry_run):
    """TODO (builder): the deterministic work on the items. Never take an approval-level action:
    queue it with runlog.inbox_manual(request, SKILL, dry_run=dry_run) instead. Return a short summary."""
    return "processed %d item(s)" % len(items)


def call_skill(args=""):
    """Judgment steps only: run the skill through the CLI so the run protocol and the guard hold."""
    cmd = ["claude", "-p", "/%s agent=%s %s" % (SKILL, NAME, args), "--permission-mode", "dontAsk",
           "--output-format", "text"]
    if ARGS.dry_run:
        print("[dry-run] would run: " + " ".join(cmd))
        return ""
    return subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main():
    global ARGS
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="compute and print; write nothing")
    ARGS = ap.parse_args()

    # require_env("EXAMPLE_API_TOKEN")  # TODO (builder): names listed in agent.yaml credentials
    state = load_state()
    items = collect(state)
    if not items:
        print("nothing new")  # an empty run writes no log line
        return 0

    summary = process(items, ARGS.dry_run)
    if MODE == "hybrid":
        # TODO (builder): pass only what the skill needs (ids, a path), not the content.
        call_skill("items=%d" % len(items))  # the skill run writes the log line, not this script
    else:
        runlog.log_run(SKILL, status="ok", summary=summary, agent=NAME,
                       items=len(items), dry_run=ARGS.dry_run)

    if ARGS.dry_run:
        print("[dry-run] state not saved")
    else:
        save_state(state)
    return 0


ARGS = argparse.Namespace(dry_run=False)

if __name__ == "__main__":
    sys.exit(main())
