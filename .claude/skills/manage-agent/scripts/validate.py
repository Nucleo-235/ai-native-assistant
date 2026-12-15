#!/usr/bin/env python3
"""Validate agents (R11): validate.py <name> | --all | --list. Python 3 stdlib only.

Prints one line per problem and exits 1 if there is any. --list prints a Markdown table.
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
ENUMS = {
    "mode": ("ai", "hybrid", "deterministic"),
    "status": ("draft", "shadow", "active", "paused", "retired"),
    "runner": ("cloud", "github-actions", "launchd", "manual"),
    "chosen_plan": ("A", "B", "C"),
}
TRIGGER_TYPES = ("schedule", "poll", "event", "manual")
SECRET_PATTERNS = [
    re.compile(r"""(?i)(?:key|token|secret|password)\w*["']?\s*[=:]\s*["'][^"'\s]{16,}["']"""),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:ghp|gho|ghs|github_pat|xox[abprs]|sk-[A-Za-z]{0,6})[-_A-Za-z0-9]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
]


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


# --- checks -----------------------------------------------------------------

def template_keys():
    with open(os.path.join(ROOT, "templates", "agents", "agent.yaml")) as fh:
        tpl = parse_yaml(re.sub(r"\{\{(\w+)\}\}", r"\1", fh.read()))
    return {k: (sorted(v) if isinstance(v, dict) else None) for k, v in tpl.items()}


def read(path):
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return None


def agent_files(adir):
    for dirpath, dirnames, files in os.walk(adir):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for f in files:
            if not f.endswith(".pyc"):
                yield os.path.join(dirpath, f)


def check(name):
    problems = []
    adir = os.path.join(ROOT, "agents", name)
    ypath = os.path.join(adir, "agent.yaml")
    text = read(ypath)
    if text is None:
        return ["agents/%s/agent.yaml not found" % name]
    try:
        d = parse_yaml(text)
    except (ValueError, IndexError) as e:
        return ["agent.yaml does not parse: %s" % e]

    for key, subs in template_keys().items():
        if key not in d:
            problems.append("agent.yaml: missing key '%s'" % key)
        elif subs:
            if not isinstance(d[key], dict):
                problems.append("agent.yaml: '%s' must be a map" % key)
            else:
                problems += ["agent.yaml: missing key '%s.%s'" % (key, s) for s in subs if s not in d[key]]
    if problems:
        return problems

    if d["name"] != name or not NAME_RE.match(str(d["name"])):
        problems.append("name '%s' must equal the folder '%s' and be lowercase-hyphen" % (d["name"], name))
    for key, allowed in ENUMS.items():
        if d.get(key) not in allowed:
            problems.append("%s '%s' not in %s" % (key, d.get(key), "|".join(allowed)))
    trig = d["trigger"]
    ttype = trig.get("type")
    if ttype not in TRIGGER_TYPES:
        problems.append("trigger.type '%s' not in %s" % (ttype, "|".join(TRIGGER_TYPES)))
    if ttype in ("schedule", "poll") and not trig.get("schedule"):
        problems.append("trigger.schedule is required for %s" % ttype)
    if ttype == "poll" and not trig.get("watermark"):
        problems.append("trigger.watermark is required for poll")
    if d.get("guardrails", {}).get("external_actions") != "inbox-manual":
        problems.append("guardrails.external_actions must be inbox-manual")

    skill = d.get("skill")
    if not skill or not os.path.isfile(os.path.join(ROOT, ".claude", "skills", str(skill), "SKILL.md")):
        problems.append("skill '%s' not found in .claude/skills/" % skill)

    task = d.get("task")
    if task is None:
        if ttype != "manual":
            problems.append("task is null but trigger.type is %s (only manual may have no task)" % ttype)
    else:
        ttext = read(os.path.join(ROOT, "tasks", "%s.yaml" % task))
        if ttext is None:
            problems.append("tasks/%s.yaml not found" % task)
        elif not re.search(r"^agent:\s*[\"']?%s[\"']?\s*(#.*)?$" % re.escape(name), ttext, re.M):
            problems.append("tasks/%s.yaml does not contain 'agent: %s'" % (task, name))

    mode = d.get("mode")
    entry = d.get("entrypoint") or ""
    if mode in ("hybrid", "deterministic"):
        etext = read(os.path.join(ROOT, entry)) if entry else None
        if etext is None:
            problems.append("entrypoint '%s' not found (required for %s)" % (entry, mode))
        else:
            if "--dry-run" not in etext:
                problems.append("entrypoint %s has no --dry-run" % entry)
            if mode == "deterministic" and "runlog" not in etext:
                problems.append("entrypoint %s does not use runlog (deterministic agents log through it)" % entry)

    creds = d.get("credentials")
    if creds is not None and not isinstance(creds, list):
        problems.append("credentials must be a list")
    for c in creds or []:
        if not isinstance(c, dict) or set(c) != {"name", "where"} or not c.get("name") or not c.get("where"):
            problems.append("credentials entries need exactly name and where (names only, never values): %s" % c)

    if not os.path.isfile(os.path.join(adir, "plan.md")):
        problems.append("plan.md not found")

    for path in agent_files(adir):
        ftext = read(path)
        rel = os.path.relpath(path, ROOT)
        if ftext is None:
            continue
        if "{{" in ftext:
            problems.append("%s: unfilled placeholder '{{'" % rel)
        for pat in SECRET_PATTERNS:
            if pat.search(ftext):
                problems.append("%s: looks like a secret (%s)" % (rel, pat.pattern[:30]))
                break
    return problems


def last_run(skill):
    best = "-"
    for path in glob.glob(os.path.join(ROOT, "ops", "log", "*.jsonl")):
        text = read(path) or ""
        for line in text.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get("skill") == skill and row.get("trigger") == "task":
                ts = str(row.get("ts") or "")
                if ts > best or best == "-":
                    best = ts
    return best


def agent_names():
    return sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(ROOT, "agents", "*", "agent.yaml"))
                  if os.path.basename(os.path.dirname(p)) != "_lib")


def list_agents():
    names = agent_names()
    if not names:
        print("No agents yet.")
        return 0
    print("| name | skill | mode | trigger | runner | status | last run |")
    print("|---|---|---|---|---|---|---|")
    for n in names:
        try:
            d = parse_yaml(read(os.path.join(ROOT, "agents", n, "agent.yaml")) or "")
        except (ValueError, IndexError):
            print("| %s | (agent.yaml does not parse) | | | | | |" % n)
            continue
        t = d.get("trigger") or {}
        detail = t.get("schedule") or t.get("source") or ""
        trigger = "%s %s" % (t.get("type", "?"), detail) if detail else str(t.get("type", "?"))
        cells = [n, d.get("skill"), d.get("mode"), trigger.strip(), d.get("runner"), d.get("status"), last_run(d.get("skill"))]
        print("| " + " | ".join(str(c if c not in (None, "") else "-").replace("|", "/") for c in cells) + " |")
    return 0


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    arg = argv[0]
    if arg == "--list":
        return list_agents()
    names = agent_names() if arg == "--all" else [arg]
    bad = 0
    for n in names:
        for p in check(n):
            print("%s: %s" % (n, p))
            bad += 1
    if not bad:
        print("ok: %s" % (", ".join(names) if names else "no agents"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
