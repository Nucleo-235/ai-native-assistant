#!/usr/bin/env python3
"""Bring template changes into an assistant built from the template (3-way merge).

  sync_template.py status              # what would change; writes nothing
  sync_template.py apply               # merge, write files, update the lock
  sync_template.py contribute OUT      # local changes to template files, as a patch for the template
  sync_template.py guess-base          # find the template commit this assistant matches best

Options: --repo URL (default: lock, else config `template.repo`), --ref BRANCH
(default main), --base SHA (override the lock; needed on the first sync, see
guess-base), --template-dir DIR (a local clone instead of fetching).

For every template-owned path (manifest.txt: the copy in the template wins):
  base   = file at the last synced template commit (config/template-lock.json)
  theirs = file at the template's ref now
  ours   = file in this working tree
  theirs == base           -> keep ours (a local change, see `contribute`)
  ours == base or missing  -> take theirs (new, changed or deleted upstream)
  ours == theirs           -> nothing
  both changed             -> `git merge-file`; clean -> written, conflict ->
                              written with markers and listed (exit 2)
The lock records the template commit after `apply`; assistant.kit_version in
config/assistant.yaml follows the template's. Stdlib + git only.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

def _root():
    """The assistant repository: the git top level of the current directory (so a
    first sync can run this script from a copy), else the repo holding this file."""
    r = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        return r.stdout.strip()
    return os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))


ROOT = _root()
LOCK = os.path.join(ROOT, "config", "template-lock.json")
DEFAULT_REPO = "https://github.com/Nucleo-235/ai-native-assistant"
MANIFEST = ".claude/skills/sync-template/manifest.txt"


def git(*args, cwd=ROOT, check=True, binary=False):
    r = subprocess.run(["git"] + list(args), cwd=cwd, capture_output=True)
    if check and r.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), r.stderr.decode(errors="replace").strip()))
    return r.stdout if binary else r.stdout.decode(errors="replace")


def lock():
    return json.load(open(LOCK)) if os.path.exists(LOCK) else {}


class Template:
    """Reads files at template commits, from a local clone or from objects fetched into this repo."""

    def __init__(self, repo, ref, local_dir):
        self.dir = local_dir or ROOT
        self.repo, self.ref, self.fetched = repo, ref, local_dir is None

    def head(self):
        if not self.fetched:
            git("fetch", "--quiet", "origin", self.ref, cwd=self.dir, check=False)
            sha = git("rev-parse", "--verify", "-q", "origin/" + self.ref, cwd=self.dir, check=False).strip()
            return sha or git("rev-parse", "HEAD", cwd=self.dir).strip()
        git("fetch", "--quiet", "--no-tags", "--depth=1", self.repo, self.ref)
        return git("rev-parse", "FETCH_HEAD").strip()

    def ensure(self, sha):
        if subprocess.run(["git", "cat-file", "-e", sha + "^{commit}"], cwd=self.dir,
                          capture_output=True).returncode == 0:
            return
        if self.fetched:
            git("fetch", "--quiet", "--no-tags", "--depth=1", self.repo, sha)
        else:
            git("fetch", "--quiet", "--depth=200", "origin", self.ref, cwd=self.dir, check=False)

    def files(self, sha):
        return set(git("ls-tree", "-r", "--name-only", sha, cwd=self.dir).split("\n")) - {""}

    def read(self, sha, path):
        r = subprocess.run(["git", "show", "%s:%s" % (sha, path)], cwd=self.dir, capture_output=True)
        return r.stdout if r.returncode == 0 else None

    def history(self, n):
        if self.fetched:
            git("fetch", "--quiet", "--no-tags", "--depth=%d" % n, self.repo, self.ref)
            tip = "FETCH_HEAD"
        else:
            tip = "origin/" + self.ref if git("rev-parse", "-q", "--verify", "origin/" + self.ref,
                                              cwd=self.dir, check=False).strip() else "HEAD"
        return git("rev-list", "--max-count=%d" % n, tip, cwd=self.dir).split()


def patterns(text):
    inc, exc = [], []
    for line in (text or "").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            (exc if line.startswith("!") else inc).append(line.lstrip("!"))
    return inc, exc


def match(path, pats):
    for p in pats:
        rx = re.escape(p).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
        if re.fullmatch(rx, path):
            return True
    return False


def owned(paths, manifest_text):
    inc, exc = patterns(manifest_text)
    return sorted(p for p in paths if match(p, inc) and not match(p, exc))


def ours(path):
    f = os.path.join(ROOT, path)
    return open(f, "rb").read() if os.path.isfile(f) else None


def plan(t, base, theirs):
    manifest = t.read(theirs, MANIFEST) or ours(MANIFEST) or b""
    paths = owned(t.files(base) | t.files(theirs), manifest.decode())
    out = []
    for path in paths:
        b, th, o = t.read(base, path), t.read(theirs, path), ours(path)
        if th == b:
            action = "keep-local" if o != b else "same"
        elif o == th:
            action = "same"
        elif o == b or (o is None and b is None):
            action = "delete" if th is None else ("add" if o is None else "update")
        elif o is None:
            action = "deleted-locally"   # removed here, changed upstream: report, do not resurrect
        elif th is None:
            action = "removed-upstream"  # changed here, deleted upstream: report, keep
        else:
            action = "merge"
        out.append({"path": path, "action": action})
    return out


def merge3(o, b, th):
    with tempfile.TemporaryDirectory() as d:
        fo, fb, ft = (os.path.join(d, n) for n in ("ours", "base", "theirs"))
        for f, data in ((fo, o), (fb, b or b""), (ft, th)):
            open(f, "wb").write(data)
        r = subprocess.run(["git", "merge-file", "-p", "-L", "local", "-L", "base", "-L", "template", fo, fb, ft],
                           capture_output=True)
        return r.stdout, r.returncode != 0


def set_kit_version(t, theirs):
    text = (t.read(theirs, "config/assistant.yaml") or b"").decode()
    m = re.search(r'^\s*kit_version:\s*"([^"]*)"', text, re.M)
    path = os.path.join(ROOT, "config", "assistant.yaml")
    if m and os.path.exists(path):
        cur = open(path).read()
        new = re.sub(r'^(\s*kit_version:\s*)"[^"]*"', lambda x: x.group(1) + '"%s"' % m.group(1), cur, count=1, flags=re.M)
        if new != cur:
            open(path, "w").write(new)
            return m.group(1)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "apply", "contribute", "guess-base"])
    ap.add_argument("out", nargs="?")
    ap.add_argument("--repo")
    ap.add_argument("--ref")
    ap.add_argument("--base")
    ap.add_argument("--template-dir")
    ap.add_argument("--depth", type=int, default=60)
    a = ap.parse_args()
    lk = lock()
    t = Template(a.repo or lk.get("repo") or DEFAULT_REPO, a.ref or lk.get("ref") or "main", a.template_dir)

    if a.cmd == "guess-base":
        here = None
        best = []
        for sha in t.history(a.depth):
            manifest = (t.read(sha, MANIFEST) or ours(MANIFEST) or b"").decode()
            if not here:
                here = manifest
            diff = sum(1 for p in owned(t.files(sha), manifest or here) if t.read(sha, p) != ours(p))
            best.append((diff, sha))
        best.sort(key=lambda x: x[0])
        print(json.dumps({"best": best[0][1] if best else None,
                          "candidates": [{"sha": s, "differing_files": d} for d, s in best[:5]]}))
        return

    base = a.base or lk.get("base")
    if not base:
        raise SystemExit("no base: run `guess-base`, then pass --base <sha> on the first sync")
    theirs = t.head()
    t.ensure(base)
    items = plan(t, base, theirs)
    changes = [i for i in items if i["action"] not in ("same", "keep-local")]

    if a.cmd == "contribute":
        if not a.out:
            raise SystemExit("usage: contribute OUT.patch")
        patch = []
        for i in items:
            if i["action"] in ("keep-local", "merge", "removed-upstream"):
                with tempfile.TemporaryDirectory() as d:
                    fb, fo = os.path.join(d, "b"), os.path.join(d, "o")
                    open(fb, "wb").write(t.read(base, i["path"]) or b"")
                    open(fo, "wb").write(ours(i["path"]) or b"")
                    r = subprocess.run(["git", "diff", "--no-index", "--src-prefix=a/", "--dst-prefix=b/", fb, fo],
                                       capture_output=True)
                    text = r.stdout.decode(errors="replace").replace(fb, i["path"]).replace(fo, i["path"])
                    text = re.sub(r"^(---|\+\+\+) ([ab])/.*$", lambda m: "%s %s/%s" % (m.group(1), m.group(2), i["path"]),
                                  text, flags=re.M)
                    patch.append(text)
        open(a.out, "w").write("".join(patch))
        print(json.dumps({"patch": a.out, "files": len(patch), "base": base,
                          "note": "apply in a template clone at its main: git apply --3way " + a.out}))
        return

    if a.cmd == "status":
        print(json.dumps({"base": base, "template": theirs, "up_to_date": base == theirs or not changes,
                          "changes": changes,
                          "local_only": [i["path"] for i in items if i["action"] == "keep-local"]}, indent=1))
        return

    conflicts, written = [], []
    for i in changes:
        p, act = i["path"], i["action"]
        f = os.path.join(ROOT, p)
        if act in ("add", "update"):
            os.makedirs(os.path.dirname(f), exist_ok=True)
            open(f, "wb").write(t.read(theirs, p))
            mode = git("ls-tree", theirs, p, cwd=t.dir).split(" ")[0]
            if mode == "100755":
                os.chmod(f, 0o755)
            written.append(p)
        elif act == "delete":
            os.remove(f)
            written.append(p)
        elif act == "merge":
            data, conflict = merge3(ours(p), t.read(base, p), t.read(theirs, p))
            open(f, "wb").write(data)
            (conflicts if conflict else written).append(p)
    kit = set_kit_version(t, theirs)
    json.dump({"repo": t.repo, "ref": t.ref, "base": theirs,
               "synced_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
              open(LOCK, "w"), indent=2)
    open(LOCK, "a").write("\n")
    print(json.dumps({"template": theirs, "written": written, "conflicts": conflicts,
                      "reported": [i for i in changes if i["action"] in ("deleted-locally", "removed-upstream")],
                      "kit_version": kit,
                      "republish_dashboard": "dashboard/index.html" in written + conflicts}, indent=1))
    sys.exit(2 if conflicts else 0)


if __name__ == "__main__":
    main()
