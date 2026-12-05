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
    wanted = {"display_name", "skill", "prefix", "language", "spreadsheet_id"}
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
