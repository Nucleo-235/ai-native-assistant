#!/usr/bin/env python3
"""Shared library of the manage-agent scripts (R11). Python 3 stdlib only.

Other scripts import it with sys.path.insert(0, <their own directory>).
Contract: .claude/rules/agents.md (sections Scorecard and review of running agents).
"""
import glob
import json
import os
import re
from datetime import datetime, timedelta, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
REVIEW_DEFAULTS = {"min_runs": 8, "window_days": 30, "empty_rate": 0.5, "judgment_rate": 0.1,
                   "error_rate": 0.3, "idle_days": 45}


def repo_root():
    return ROOT


def parse_ts(value):
    try:
        return datetime.strptime(str(value)[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def read_jsonl(path):
    rows = []
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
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


# --- a small YAML reader, good enough for agent.yaml ------------------------

def strip_comment(line):
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == "\\" and quote == '"':
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def split_top(s):
    """Split on commas outside quotes and brackets."""
    parts, depth, quote, cur = [], 0, None, ""
    for ch in s:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


def scalar(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] == '"':
        return re.sub(r"\\(.)", r"\1", s[1:-1])
    if len(s) >= 2 and s[0] == s[-1] == "'":
        return s[1:-1].replace("''", "'")
    if s in ("null", "~", "Null", "NULL"):
        return None
    return s


def value(s):
    s = s.strip()
    if s.startswith("["):
        return [value(p) for p in split_top(s[1:s.rindex("]")])]
    if s.startswith("{"):
        out = {}
        for p in split_top(s[1:s.rindex("}")]):
            k, _, v = p.partition(":")
            out[k.strip()] = value(v)
        return out
    return scalar(s)


def parse_yaml(text):
    """Top-level scalars, one-level maps, inline lists/maps, block lists of inline maps or scalars."""
    lines = []
    for raw in text.splitlines():
        line = strip_comment(raw)
        if line.strip():
            lines.append(line)
    out, i = {}, 0
    while i < len(lines):
        line = lines[i]
        if line[0] in " \t":
            raise ValueError("unexpected indentation: " + line.strip())
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not m:
            raise ValueError("cannot parse line: " + line.strip())
        key, rest = m.group(1), m.group(2)
        i += 1
        if rest != "":
            out[key] = value(rest)
            continue
        block = []
        while i < len(lines) and lines[i][0] in " \t":
            block.append(lines[i].strip())
            i += 1
        if block and block[0].startswith("- "):
            out[key] = [value(b[2:]) for b in block if b.startswith("- ")]
        elif block:
            sub = {}
            for b in block:
                mm = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", b)
                if not mm:
                    raise ValueError("cannot parse line: " + b)
                sub[mm.group(1)] = value(mm.group(2))
            out[key] = sub
        else:
            out[key] = None
    return out


# --- agents, log, inbox -----------------------------------------------------

def load_agents():
    """agents/*/agent.yaml as dicts (skipping _lib and files that do not parse)."""
    out = []
    for path in sorted(glob.glob(os.path.join(ROOT, "agents", "*", "agent.yaml"))):
        if os.path.basename(os.path.dirname(path)) == "_lib":
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                d = parse_yaml(fh.read())
        except (OSError, ValueError, IndexError):
            continue
        if isinstance(d, dict) and d.get("name"):
            out.append(d)
    return out


def load_log(days=None):
    """Rows of ops/log/*.jsonl; with days, only rows newer than that many days."""
    since = datetime.now(timezone.utc) - timedelta(days=days) if days is not None else None
    rows = []
    for path in sorted(glob.glob(os.path.join(ROOT, "ops", "log", "*.jsonl"))):
        for row in read_jsonl(path):
            if since is not None:
                ts = parse_ts(row.get("ts"))
                if ts is None or ts < since:
                    continue
            rows.append(row)
    return rows


def load_inbox():
    return read_jsonl(os.path.join(ROOT, "ops", "inbox.jsonl"))


def summary_json(row):
    """The trailing JSON object of row['summary'] as a dict; {} when there is none."""
    s = str(row.get("summary") or "").rstrip()
    end = s.rfind("}")
    if end < 0:
        return {}
    for i, ch in enumerate(s[:end + 1]):  # leftmost start first: the outermost object wins
        if ch == "{":
            try:
                obj = json.loads(s[i:end + 1])
            except ValueError:
                continue
            if isinstance(obj, dict):
                return obj
    return {}


# --- thresholds -------------------------------------------------------------

def policy_section(*path):
    """Lines of the nested block config/model-policy.yaml -> path[0] -> path[1] ... (comments kept)."""
    try:
        with open(os.path.join(ROOT, "config", "model-policy.yaml"), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return []
    min_indent = 0
    for key in path:
        found = None
        for i, ln in enumerate(lines):
            m = re.match(r"^( *)%s:\s*(?:#.*)?$" % re.escape(key), ln)
            if m and len(m.group(1)) >= min_indent:
                found = (i, len(m.group(1)))
                break
        if not found:
            return []
        i, ind = found
        block = []
        for ln in lines[i + 1:]:
            if ln.strip() and not ln.lstrip().startswith("#") and len(ln) - len(ln.lstrip()) <= ind:
                break
            block.append(ln)
        lines, min_indent = block, ind + 1
    return lines


def policy_numbers(path, defaults):
    out = dict(defaults)
    block = "\n".join(policy_section(*path))
    for key, dflt in defaults.items():
        m = re.search(r"^\s+%s:\s*(\d+(?:\.\d+)?)" % key, block, re.M)
        if m:
            out[key] = int(m.group(1)) if isinstance(dflt, int) else float(m.group(1))
    return out


def review_config():
    """Thresholds of agents.review in config/model-policy.yaml."""
    return policy_numbers(("agents", "review"), REVIEW_DEFAULTS)


# --- runs and scorecard -----------------------------------------------------

def agent_runs(agent, rows):
    """Task-triggered log rows that belong to the agent."""
    name = agent.get("name")
    task_rows = [r for r in rows if r.get("trigger") == "task"]
    if any(summary_json(r).get("agent") == name for r in rows):
        return [r for r in task_rows if summary_json(r).get("agent") == name]
    # no row names this agent: fall back to its skill, only when that skill belongs to one agent
    skill = agent.get("skill")
    sharing = [a for a in load_agents() if a.get("skill") == skill]
    if skill and len(sharing) <= 1:
        return [r for r in task_rows if r.get("skill") == skill and not summary_json(r).get("agent")]
    return []


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def stats(agent, rows, inbox_rows):
    """last_run, runs_30d, ok_30d, review_open, flag (+ evidence, a short string for the flag)."""
    cfg = review_config()
    now = datetime.now(timezone.utc)
    runs = []
    for r in agent_runs(agent, rows):
        ts = parse_ts(r.get("ts"))
        if ts is not None:
            runs.append((ts, r))
    window = [r for ts, r in runs if ts >= now - timedelta(days=cfg["window_days"])]
    n = len(window)
    ok = sum(1 for r in window if r.get("status") == "ok")
    last = max((ts for ts, _ in runs), default=None)
    skill = agent.get("skill")
    review_open = sum(1 for r in inbox_rows if r.get("source") == "task" and r.get("target_skill") == skill
                      and r.get("status") in ("manual", "open"))

    flag, evidence = "", ""
    bad = n - ok
    sums = [summary_json(r) for r in window]
    if n >= 3 and bad / n >= cfg["error_rate"]:
        flag, evidence = "failing", "%d of %d runs were not ok" % (bad, n)
    if not flag and agent.get("mode") == "ai" and n >= cfg["min_runs"]:
        empty = sum(1 for s in sums if s.get("items") == 0)
        if empty / n >= cfg["empty_rate"]:
            flag, evidence = "gate", "%d of %d runs had nothing to do" % (empty, n)
    if not flag:
        judged = [s["judgment"] for s in sums if isinstance(s.get("judgment"), list)]
        if len(judged) >= cfg["min_runs"]:
            steps = agent.get("steps") if isinstance(agent.get("steps"), list) else []
            for st in steps:
                if isinstance(st, dict) and st.get("kind") == "ai" and st.get("id"):
                    hits = sum(1 for j in judged if st["id"] in j)
                    if hits / len(judged) < cfg["judgment_rate"]:
                        flag = "promote:%s" % st["id"]
                        evidence = "step %s changed the output in %d of %d runs" % (st["id"], hits, len(judged))
                        break
    if not flag and agent.get("status") in ("shadow", "active"):
        created = parse_ts("%sT00:00:00" % agent.get("created")) if agent.get("created") else None
        limit = now - timedelta(days=cfg["idle_days"])
        if created is not None and created < limit and (last is None or last < limit):
            flag = "idle"
            evidence = ("no run in %d days" % cfg["idle_days"]) if last else "no run since it was created"
    return {"last_run": _iso(last) if last else "", "runs_30d": n, "ok_30d": ok,
            "review_open": review_open, "flag": flag, "evidence": evidence}
