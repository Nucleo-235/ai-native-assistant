"""Shared helpers for the assistant's hooks. Python 3.9+, stdlib only."""
import json
import os
import re
import sys
import tempfile

STATE_DIR = os.path.join(os.environ.get("TMPDIR") or tempfile.gettempdir(), "ai-native-assistant")
SKILL_PROMPT = re.compile(r"^\s*(?:execute\s+)?/([a-z0-9][a-z0-9-]*)", re.IGNORECASE)
# Per-turn opt-outs typed by the titular at the very start of the prompt.
OPT_OUT_PROMPT = re.compile(r"^\s*!(direct|maintenance)(?=\s|$)", re.IGNORECASE)
DIRECT = "#direct"            # guard open for the turn; skills/tasks paths and git stay guarded
MAINTENANCE = "#maintenance"  # guard fully off for the turn (one-turn ASSISTANT_GUARD=off)


def read_input():
    try:
        return json.load(sys.stdin)
    except Exception:
        return {}


def project_dir():
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def state_path(data):
    os.makedirs(STATE_DIR, exist_ok=True)
    sid = str(data.get("session_id") or "no-session")
    sid = re.sub(r"[^A-Za-z0-9_.-]", "_", sid)
    return os.path.join(STATE_DIR, sid + ".state")


def read_skills(data):
    """Skills invoked since the last user prompt, in order."""
    try:
        with open(state_path(data)) as fh:
            return [line.strip() for line in fh if line.strip()]
    except FileNotFoundError:
        return []


def write_skills(data, skills):
    with open(state_path(data), "w") as fh:
        fh.write("\n".join(skills) + ("\n" if skills else ""))


def add_skill(data, name):
    skills = read_skills(data)
    if name and name not in skills:
        skills.append(name)
        write_skills(data, skills)


def skill_exists(name):
    return os.path.isfile(os.path.join(project_dir(), ".claude", "skills", name, "SKILL.md"))


def guard_off():
    return os.environ.get("ASSISTANT_GUARD", "").lower() in ("off", "0", "false")


def config_summary():
    """Cheap read of config/assistant.yaml without a YAML parser."""
    path = os.path.join(project_dir(), "config", "assistant.yaml")
    wanted = {"display_name", "skill", "prefix", "language", "spreadsheet_id", "ops_branch",
              "checkpoint_commits"}
    found = {}
    try:
        with open(path) as fh:
            for line in fh:
                m = re.match(r"^\s*([a-z_]+):\s*\"?([^\"#]*?)\"?\s*(?:#.*)?$", line)
                if m and m.group(1) in wanted and m.group(2).strip():
                    found.setdefault(m.group(1), m.group(2).strip())
    except FileNotFoundError:
        pass
    return found


def emit(obj):
    sys.stdout.write(json.dumps(obj))
    sys.stdout.flush()


# --- R10 enforcement: guard config, approval tokens -------------------------
import fnmatch  # noqa: E402
import time  # noqa: E402

GATE_MARK = re.compile(r"\[gate:([A-Za-z0-9._-]+)\]")
APPROVE_ANSWER = re.compile(r"^\s*(approve|aprova|aprovar|aprovado|aprovo|sim|yes)\b", re.IGNORECASE)


def load_guard():
    path = os.path.join(project_dir(), "config", "guard.json")
    try:
        with open(path) as fh:
            return json.load(fh)
    except Exception:
        return {}


def matches(name, patterns):
    return any(fnmatch.fnmatchcase(name, p) for p in patterns or [])


def approvals_path(data):
    return state_path(data)[: -len(".state")] + ".approvals"


def add_approval(data, task_id):
    path = approvals_path(data)
    try:
        with open(path) as fh:
            items = json.load(fh)
    except Exception:
        items = []
    items.append({"task_id": task_id, "ts": time.time()})
    with open(path, "w") as fh:
        json.dump(items, fh)


def active_approvals(data, ttl_minutes):
    try:
        with open(approvals_path(data)) as fh:
            items = json.load(fh)
    except Exception:
        return []
    cutoff = time.time() - 60 * float(ttl_minutes or 30)
    return [i for i in items if i.get("ts", 0) >= cutoff]


def allowed_sheets():
    """Central Sheet + ids declared by skills (sheet_id in SKILL.md or data-schema.yaml)
    + sheets_allowed in config/guard.json."""
    ids = set(load_guard().get("sheets_allowed") or [])
    sid = config_summary().get("spreadsheet_id")
    if sid:
        ids.add(sid)
    root = os.path.join(project_dir(), ".claude", "skills")
    pat = re.compile(r"(?:sheet_id|spreadsheet_id)\s*:\s*\"?([A-Za-z0-9_-]{20,})")
    for dirpath, _, files in os.walk(root):
        for f in files:
            if f in ("SKILL.md", "data-schema.yaml"):
                try:
                    with open(os.path.join(dirpath, f)) as fh:
                        ids.update(pat.findall(fh.read()))
                except Exception:
                    pass
    return ids


def bash_write_targets(cmd, protected):
    """Heuristic: return the first protected path a shell command would write, else ''.
    Checks redirection targets, in-place editors, and the destination of cp/mv/ln/
    rm/chmod/truncate/git checkout|restore|rm|mv. Reads (cat, cp from) pass."""
    import shlex

    def prot(arg):
        a = arg.strip("'\"")
        root = project_dir().rstrip("/") + "/"
        a = a[len(root):] if a.startswith(root) else a
        a = a[2:] if a.startswith("./") else a
        for p in protected:
            if a == p.rstrip("/") or a.startswith(p):
                return p
        return ""

    for m in re.finditer(r">>?\s*([^\s;&|]+)", cmd):
        hit = prot(m.group(1))
        if hit:
            return hit
    for seg in re.split(r"&&|\|\||;|\|", cmd):
        try:
            toks = shlex.split(seg)
        except ValueError:
            toks = seg.split()
        if not toks:
            continue
        head = toks[0]
        args = [x for x in toks[1:] if not x.startswith("-")]
        if head == "git" and args[:1] and args[0] in ("checkout", "restore", "rm", "mv", "apply", "reset"):
            targets = args[1:]
        elif head in ("cp", "mv", "ln", "install"):
            targets = args[-1:]
        elif head in ("rm", "chmod", "truncate", "tee", "touch", "mkdir", "rmdir"):
            targets = args
        elif head in ("sed", "perl") and any(x.startswith("-i") for x in toks[1:]):
            targets = args
        else:
            continue
        for a in targets:
            hit = prot(a)
            if hit:
                return hit
    return ""
