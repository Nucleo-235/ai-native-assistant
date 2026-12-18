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
# A subagent's report and a background-task notice arrive as prompts too. They continue the
# turn the titular started, so they must not reset its state (they never add to it).
CONTINUATION_PROMPT = re.compile(
    r"^\s*(?:Another Claude session sent a message|<agent-message\b|\[Subagent hand-back\]|<task-notification>)")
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


# --- R9: which git commands a shell line really runs, and in which repo -----
import subprocess  # noqa: E402

_HEREDOC = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
_SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", "\n", ";;", "|&"}
_WRAPPERS = {"env", "command", "sudo", "nohup", "time", "exec", "xargs", "nice"}
_SHELLS = {"bash", "sh", "zsh", "dash"}


def strip_heredocs(cmd):
    """Drop heredoc bodies, so text fed to a command on stdin is not read as commands."""
    out, lines, i = [], cmd.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for m in _HEREDOC.finditer(line):
            tabs, word = m.group(1) == "-", m.group(3)
            while i < len(lines):
                body = lines[i].lstrip("\t") if tabs else lines[i]
                i += 1
                if body.strip() == word:
                    break
    return "\n".join(out)


def _tokens(text):
    import shlex
    lex = shlex.shlex(text, posix=True, punctuation_chars="();<>|&\n")
    lex.whitespace = " \t\r"
    lex.whitespace_split = True
    return list(lex)


def git_invocations(cmd, cwd, _depth=0):
    """Return [(subcommand, args, dir)] for every `git` command the shell line runs.
    Follows `cd`, `git -C`, env prefixes, wrappers (env, sudo, xargs...) and `bash -c`.
    Text inside quotes, comments and heredoc bodies is not a command. When the line
    cannot be parsed, any literal "git commit"/"git push" counts (fail closed)."""
    found = []
    cwd = cwd or project_dir()
    try:
        toks = _tokens(strip_heredocs(cmd))
    except ValueError:
        for sub in ("commit", "push"):
            if re.search(r"\bgit\b[^\n;&|]*\b" + sub + r"\b", cmd):
                found.append((sub, [], cwd))
        return found
    if ("$(" in cmd or "`" in cmd) and re.search(r"\bgit\b[^\n;&|]*\b(commit|push)\b", cmd):
        for m in re.finditer(r"\bgit\b[^\n;&|]*\b(commit|push)\b", cmd):
            found.append((m.group(1), [], cwd))
    simple, cmds = [], []
    for t in toks + ["\n"]:
        if t in _SEPARATORS:
            if simple:
                cmds.append(simple)
            simple = []
        else:
            simple.append(t)
    for words in cmds:
        while words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):
            words = words[1:]
        while words and os.path.basename(words[0]) in _WRAPPERS:
            words = [w for w in words[1:] if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w)]
            while words and words[0].startswith("-"):
                words = words[1:]
        if not words:
            continue
        head = os.path.basename(words[0])
        if head == "cd":
            target = words[1] if len(words) > 1 else os.path.expanduser("~")
            if target != "-":
                cwd = os.path.normpath(os.path.join(cwd, os.path.expanduser(target)))
            continue
        if head in _SHELLS and "-c" in words[1:] and _depth < 3:
            i = words.index("-c")
            if i + 1 < len(words):
                found += git_invocations(words[i + 1], cwd, _depth + 1)
            continue
        if head == "eval" and _depth < 3:
            found += git_invocations(" ".join(words[1:]), cwd, _depth + 1)
            continue
        if head != "git":
            continue
        d, i = cwd, 1
        while i < len(words) and words[i].startswith("-"):
            opt = words[i]
            if opt == "-C" and i + 1 < len(words):
                d = os.path.normpath(os.path.join(d, os.path.expanduser(words[i + 1])))
                i += 2
            elif opt in ("-c", "--git-dir", "--work-tree", "--namespace") and i + 1 < len(words):
                i += 2
            else:
                i += 1
        if i < len(words):
            found.append((words[i], words[i + 1:], d))
    return found


def _git(d, *args):
    try:
        out = subprocess.run(["git", "-C", d, *args], capture_output=True, text=True, timeout=5)
        return out.stdout.strip() if out.returncode == 0 else ""
    except Exception:
        return ""


def repo_id(d):
    """Shared git dir of the repository holding `d` (the same for all its worktrees), or ''."""
    common = _git(d, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return os.path.realpath(common) if common else ""


def repo_top(d):
    return _git(d, "rev-parse", "--show-toplevel")


def repo_branch(d):
    """Current branch name, or '' for a detached HEAD. Uses symbolic-ref so an unborn
    branch (a new repo before its first commit) still counts as that branch;
    `rev-parse --abbrev-ref HEAD` fails there and read as detached."""
    return _git(d, "symbolic-ref", "--short", "-q", "HEAD")


def is_assistant_repo(d):
    """True when `d` is inside this assistant's repository (any of its worktrees),
    or when it is not a git repository at all (the stricter assistant rule applies)."""
    rid = repo_id(d)
    return not rid or rid == repo_id(project_dir())


def push_problems(args, branch, protected):
    """Why a `git push` with these args is unsafe: forced, deletes, pushes every branch,
    or lands on a protected branch. Empty list when it is fine."""
    problems = []
    flags = [a for a in args if a.startswith("-")]
    pos = [a for a in args if not a.startswith("-")]
    if any(f in ("--force", "-f", "--mirror", "--prune") or f.startswith("--force-with-lease")
           or f.startswith("--force-if-includes") for f in flags):
        problems.append("forced")
    if any(f in ("--delete", "-d", "--all", "--mirror") for f in flags):
        problems.append("deletes or pushes every branch")
    specs = pos[1:] or ["HEAD"]
    for spec in specs:
        if spec.startswith("+"):
            problems.append("forced")
            spec = spec[1:]
        if spec.startswith(":"):
            problems.append("deletes a remote branch")
        dest = spec.split(":", 1)[-1]
        dest = dest[len("refs/heads/"):] if dest.startswith("refs/heads/") else dest
        if dest == "HEAD":
            dest = branch
        if dest in protected:
            problems.append(f"lands on protected branch '{dest}'")
    return problems
