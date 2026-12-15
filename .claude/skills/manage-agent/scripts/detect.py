#!/usr/bin/env python3
"""Find function skills that repeat from chat and may deserve an agent (R11).

  detect.py [--skills a,b,c] [--days N] [--min-runs N]
  detect.py --mark <skill> <built|later|never>

Reads ops/log/*.jsonl; prints one JSON object per candidate. Python 3 stdlib only.
"""
import argparse
import glob
import json
import os
import re
import signal
import statistics
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
OFFERS = os.path.join(ROOT, "ops", "agent-offers.jsonl")
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def policy():
    """min_runs, window_days, snooze_days from config/model-policy.yaml (agents.detect)."""
    out = {"min_runs": 3, "window_days": 30, "snooze_days": 30}
    try:
        text = open(os.path.join(ROOT, "config", "model-policy.yaml")).read()
    except OSError:
        return out
    m = re.search(r"^agents:\s*\n((?:[ \t]+.*\n?|\n)*)", text, re.M)
    block = m.group(1) if m else ""
    for key in out:
        k = re.search(r"^\s+%s:\s*(\d+)" % key, block, re.M)
        if k:
            out[key] = int(k.group(1))
    return out


def parse_ts(value):
    try:
        return datetime.strptime(str(value)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def read_jsonl(path):
    rows = []
    try:
        with open(path) as fh:
            for line in fh:
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if isinstance(obj, dict):
                    rows.append(obj)
    except OSError:
        pass
    return rows


def frontmatter_kind(skill):
    path = os.path.join(ROOT, ".claude", "skills", skill, "SKILL.md")
    try:
        text = open(path).read()
    except OSError:
        return None
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return None
    k = re.search(r"^\s+kind:\s*([a-z]+)", m.group(1), re.M)
    return k.group(1) if k else None


def agent_skills():
    """Skills that already have a non-retired agent."""
    out = set()
    for path in glob.glob(os.path.join(ROOT, "agents", "*", "agent.yaml")):
        try:
            text = open(path).read()
        except OSError:
            continue
        s = re.search(r"^skill:\s*([A-Za-z0-9-]+)", text, re.M)
        st = re.search(r"^status:\s*([a-z]+)", text, re.M)
        if s and (not st or st.group(1) != "retired"):
            out.add(s.group(1))
    return out


def cadence(days):
    """days: sorted distinct dates. Returns the cadence label."""
    if len(days) < 3:
        return "irregular"
    gaps = [(b - a).days for a, b in zip(days, days[1:])]
    med = statistics.median(gaps)
    if len(days) >= 5 and 0.5 <= med <= 1.5:
        return "daily"
    if 6 <= med <= 8:
        top, n = Counter(d.weekday() for d in days).most_common(1)[0]
        if n / len(days) >= 0.6:
            return "weekly-" + WEEKDAYS[top]
    if 27 <= med <= 32:
        return "monthly"
    return "irregular"


def mark(skill, answer):
    row = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "skill": skill, "answer": answer}
    os.makedirs(os.path.dirname(OFFERS), exist_ok=True)
    with open(OFFERS, "a") as fh:
        fh.write(json.dumps(row) + "\n")
    print(json.dumps(row))


def main():
    pol = policy()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--skills", help="comma-separated skill names to consider")
    ap.add_argument("--days", type=int, default=pol["window_days"])
    ap.add_argument("--min-runs", type=int, default=pol["min_runs"])
    ap.add_argument("--mark", nargs=2, metavar=("SKILL", "ANSWER"))
    args = ap.parse_args()

    if args.mark:
        if args.mark[1] not in ("built", "later", "never"):
            ap.error("answer must be built, later or never")
        mark(*args.mark)
        return 0

    now = datetime.now(timezone.utc)
    since = now - timedelta(days=args.days)
    wanted = {s.strip() for s in args.skills.split(",") if s.strip()} if args.skills else None

    runs = {}  # skill -> {task_id: ts}
    for path in sorted(glob.glob(os.path.join(ROOT, "ops", "log", "*.jsonl"))):
        for row in read_jsonl(path):
            if row.get("trigger") != "chat":
                continue
            skill, tid, ts = row.get("skill"), row.get("task_id"), parse_ts(row.get("ts"))
            if not isinstance(skill, str) or not skill or not tid or ts is None or ts < since:
                continue
            if wanted is not None and skill not in wanted:
                continue
            runs.setdefault(skill, {}).setdefault(tid, ts)

    offers = {}
    for row in read_jsonl(OFFERS):
        if row.get("skill"):
            offers[row["skill"]] = row  # last row wins
    has_agent = agent_skills()
    kinds = {}

    for skill in sorted(runs):
        if skill not in kinds:
            kinds[skill] = frontmatter_kind(skill)
        if kinds[skill] != "function" or skill in has_agent:
            continue
        tss = runs[skill]
        state, count = "new", len(tss)
        offer = offers.get(skill)
        if offer:
            ans = offer.get("answer")
            if ans in ("never", "built"):
                continue
            if ans == "later":
                ots = parse_ts(offer.get("ts"))
                if ots is not None:
                    if now - ots < timedelta(days=pol["snooze_days"]):
                        continue
                    count = sum(1 for t in tss.values() if t > ots)
                state = "later"
        if count < args.min_runs:
            continue
        days = sorted({t.date() for t in tss.values()})
        cad = cadence(days)
        print(json.dumps({
            "skill": skill, "runs": count, "window_days": args.days, "cadence": cad,
            "confidence": "repetition" if cad == "irregular" else "trigger",
            "state": state, "last_run": max(tss.values()).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }))
    return 0


if __name__ == "__main__":
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    sys.exit(main())
