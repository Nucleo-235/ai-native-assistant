#!/usr/bin/env python3
"""Land an ops commit on the ops branch, whatever branch the run is on.

Usage: push_ops.py --ops-branch main [--remote origin]

1. Branch carries only ops:/chore(setup): commits ahead of <remote>/<ops>:
   push HEAD:<ops> (fast-forward).
2. Otherwise (structural work, merge commits) or the push is rejected:
   replay the branch's ops:/chore(setup): commits that are not yet on
   <remote>/<ops> (git cherry), oldest first, onto <remote>/<ops> in a
   temporary worktree and push that. Conflicts in append-only mirror files (ops/log/*.jsonl,
   ops/inbox.jsonl, ops/deliverables.jsonl, ops/decisions.md) are resolved by union; any other
   conflict aborts (exit 3) and leaves the commit local.
3. Then bring <remote>/<ops> back into the current branch (merge, same union
   rule) and push the current branch, so its PR no longer carries those lines.

Prints one JSON line: {"ops_push": ..., "branch_push": ..., "detail": ...}.
Exit 0 when the commit reached <ops>; 2 no remote; 3 conflict; 4 push failed.
Stdlib only, Python 3.9+."""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

UNION = re.compile(r"^ops/(log/[^/]+\.jsonl|inbox\.jsonl|deliverables\.jsonl|decisions\.md)$")
OPS_SUBJECT = re.compile(r"^(ops:|chore\(setup\):)")


def git(*args, cwd=None, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()[:300]}")
    return r


def out(**kw):
    print(json.dumps(kw))


def key_of(path, line):
    """Identity of a mirror line, so a changed line replaces instead of duplicating."""
    if path.endswith(".jsonl"):
        try:
            d = json.loads(line)
        except Exception:
            return line
        if "deliverable_id" in d:
            return "deliverable:" + str(d["deliverable_id"])
        if "task_id" in d:
            return "task_id:" + str(d["task_id"])
        if "ts" in d and "request" in d:
            return "inbox:" + str(d["ts"]) + "|" + str(d["request"])
    return line


def union(path, ours, theirs):
    """ours = base version whose order is kept, theirs = overlay. Keep every
    line of ours; a theirs line with the same key replaces it; new theirs
    lines are appended in their order."""
    o = ours.splitlines()
    t = theirs.splitlines()
    tkeys = {key_of(path, l): l for l in t if l.strip()}
    seen = set()
    res = []
    for l in o:
        k = key_of(path, l) if l.strip() else None
        if k and k in tkeys:
            res.append(tkeys[k])
            seen.add(k)
        else:
            res.append(l)
            if k:
                seen.add(k)
    for l in t:
        k = key_of(path, l) if l.strip() else None
        if k and k not in seen:
            res.append(l)
            seen.add(k)
    return "\n".join(res) + "\n"


def resolve(cwd, base_ref, overlay_ref):
    """Resolve conflicted paths by union; False if any path is not union-safe."""
    cwd = cwd or os.getcwd()
    paths = git("diff", "--name-only", "--diff-filter=U", cwd=cwd).stdout.split()
    if not paths:
        return False, "conflict outside the index"
    for p in paths:
        if not UNION.match(p):
            return False, p
    for p in paths:
        ours = git("show", f"{base_ref}:{p}", cwd=cwd, check=False).stdout
        theirs = git("show", f"{overlay_ref}:{p}", cwd=cwd, check=False).stdout
        with open(os.path.join(cwd, p), "w") as fh:
            fh.write(union(p, ours, theirs))
        git("add", p, cwd=cwd)
    return True, ""


def pending_ops_commits(remote, ops):
    """Non-merge ops commits on HEAD whose change is not on <remote>/<ops>, oldest first."""
    res = []
    for line in git("cherry", f"{remote}/{ops}", "HEAD").stdout.splitlines():
        mark, sha = line.split()[:2]
        if mark != "+":
            continue
        subj = git("log", "-1", "--format=%s", sha).stdout.strip()
        parents = git("rev-list", "--parents", "-n", "1", sha).stdout.split()
        if OPS_SUBJECT.match(subj) and len(parents) == 2:
            res.append(sha)
    return res


def replay(remote, ops, shas):
    tmp = tempfile.mkdtemp(prefix="ops-replay-")
    try:
        git("worktree", "add", "--detach", tmp, f"{remote}/{ops}")
        for sha in shas:
            st, detail = pick(tmp, remote, ops, sha)
            if st == "conflict":
                return st, detail
        if git("diff", "--quiet", f"{remote}/{ops}", "HEAD", cwd=tmp, check=False).returncode == 0:
            return "already", "content already on the ops branch"
        p = git("push", remote, f"HEAD:{ops}", cwd=tmp, check=False)
        return ("pushed" if p.returncode == 0 else "rejected"), p.stderr.strip()[-200:]
    finally:
        git("worktree", "remove", "--force", tmp, check=False)


def pick(tmp, remote, ops, sha):
    if True:
        r = git("cherry-pick", sha, cwd=tmp, check=False)
        if r.returncode != 0:
            ok, bad = resolve(tmp, "HEAD", sha)
            if not ok:
                git("cherry-pick", "--abort", cwd=tmp, check=False)
                return "conflict", bad
            if git("diff", "--cached", "--quiet", cwd=tmp, check=False).returncode == 0:
                git("cherry-pick", "--skip", cwd=tmp, check=False)
                return "skipped", ""
            env = dict(os.environ, GIT_EDITOR="true")
            c = subprocess.run(["git", "cherry-pick", "--continue"], cwd=tmp, env=env,
                               capture_output=True, text=True)
            if c.returncode != 0:
                git("cherry-pick", "--abort", cwd=tmp, check=False)
                return "conflict", c.stderr.strip()[:200]
        return "picked", ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ops-branch", required=True)
    ap.add_argument("--remote", default="origin")
    a = ap.parse_args()
    ops, remote = a.ops_branch, a.remote
    branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()

    if git("fetch", remote, ops, check=False).returncode != 0:
        out(ops_push="skipped", branch_push="skipped", detail="no remote or fetch failed")
        return 2

    shas = pending_ops_commits(remote, ops)
    if not shas:
        status = "already"
    else:
        subjects = git("log", f"{remote}/{ops}..HEAD", "--format=%s").stdout.splitlines()
        status = "rejected"
        if subjects and all(OPS_SUBJECT.match(s) for s in subjects):
            if git("push", remote, f"HEAD:{ops}", check=False).returncode == 0:
                status = "pushed"
        if status != "pushed":
            for _ in range(2):  # one retry if someone pushed meanwhile
                git("fetch", remote, ops, check=False)
                shas = pending_ops_commits(remote, ops)
                status, detail = replay(remote, ops, shas) if shas else ("already", "")
                if status != "rejected":
                    break
            if status == "already":
                pass
            elif status == "conflict":
                out(ops_push="conflict", branch_push="skipped", detail=f"not union-safe: {detail}")
                return 3
            elif status != "pushed":
                out(ops_push="failed", branch_push="skipped", detail=detail)
                return 4

    branch_push = "skipped"
    if branch not in ("HEAD", ops):
        git("fetch", remote, ops, check=False)
        m = git("merge", "--no-edit", f"{remote}/{ops}", check=False)
        if m.returncode != 0:
            ok, bad = resolve(None, f"{remote}/{ops}", "HEAD")
            if ok:
                env = dict(os.environ, GIT_EDITOR="true")
                c = subprocess.run(["git", "commit", "--no-edit"], env=env, capture_output=True, text=True)
                if c.returncode != 0:
                    git("merge", "--abort", check=False)
                    out(ops_push=status, branch_push="merge-failed", detail=c.stderr.strip()[:200])
                    return 0
            else:
                git("merge", "--abort", check=False)
                out(ops_push=status, branch_push="merge-conflict", detail=f"not union-safe: {bad}")
                return 0
        b = git("push", "-u", remote, "HEAD", check=False)
        branch_push = "pushed" if b.returncode == 0 else "failed"
    out(ops_push=status, branch_push=branch_push, detail="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
