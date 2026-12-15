#!/usr/bin/env python3
"""Create agents/<name>/agent.yaml (and scripts/run.py for hybrid/deterministic, or external/ for
runner external) from templates/agents/.

Called by manage-agent (Create step 7). Python 3 stdlib only.
"""
import argparse
import os
import re
import sys
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MODES = ("ai", "hybrid", "deterministic")
TRIGGERS = ("schedule", "poll", "event", "manual")
RUNNERS = ("cloud", "github-actions", "launchd", "manual", "external")


def fill(text, values):
    for k, v in values.items():
        text = text.replace("{{%s}}" % k, v)
    return text


def dq(value):
    """Escape for use inside a double-quoted YAML scalar."""
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def plain(value):
    """An unquoted YAML scalar when safe, else double-quoted."""
    if re.search(r"(^[\s\-?:,\[\]{}#&*!|>'\"%@`])|(: )|( #)|(\s$)", value) or value == "":
        return '"%s"' % dq(value)
    return value


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--name", required=True)
    ap.add_argument("--skill", required=True)
    ap.add_argument("--mode", required=True)
    ap.add_argument("--trigger-type", required=True)
    ap.add_argument("--schedule", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--runner", required=True)
    ap.add_argument("--task", default="null")
    ap.add_argument("--lands-in", required=True)
    ap.add_argument("--review-load", required=True)
    ap.add_argument("--chosen-plan", required=True)
    ap.add_argument("--description", required=True)
    ap.add_argument("--external-system", default="", help="required with --runner external (apps-script, ...)")
    ap.add_argument("--force", action="store_true", help="skip the skill-exists and agent-exists checks")
    a = ap.parse_args()

    errors = []
    if not NAME_RE.match(a.name):
        errors.append("name must match ^[a-z0-9]+(-[a-z0-9]+)*$")
    if a.mode not in MODES:
        errors.append("mode must be one of " + "|".join(MODES))
    if a.trigger_type not in TRIGGERS:
        errors.append("trigger type must be one of " + "|".join(TRIGGERS))
    if a.runner not in RUNNERS:
        errors.append("runner must be one of " + "|".join(RUNNERS))
    if a.chosen_plan not in ("A", "B", "C"):
        errors.append("chosen-plan must be A, B or C")
    if not NAME_RE.match(a.skill):
        errors.append("skill must be lowercase letters, digits and hyphens")
    elif not a.force and not os.path.isfile(os.path.join(ROOT, ".claude", "skills", a.skill, "SKILL.md")):
        errors.append("skill not found: .claude/skills/%s/SKILL.md (use --force to skip)" % a.skill)
    external = a.runner == "external"
    if external and not a.external_system.strip():
        errors.append("--external-system is required with --runner external")
    if not external and a.external_system:
        errors.append("--external-system is only valid with --runner external")
    if a.external_system and not NAME_RE.match(a.external_system):
        errors.append("external system must be lowercase letters, digits and hyphens (apps-script)")
    task = "null" if external or a.task in ("", "null", "None") else a.task
    if task != "null" and not NAME_RE.match(task):
        errors.append("task must be a task name (lowercase, digits, hyphens) or null")
    adir = os.path.join(ROOT, "agents", a.name)
    if not errors and os.path.exists(os.path.join(adir, "agent.yaml")) and not a.force:
        errors.append("agents/%s/agent.yaml already exists (use --force to overwrite)" % a.name)
    if errors:
        for e in errors:
            print("error: " + e, file=sys.stderr)
        return 1

    values = {
        "name": a.name, "description": dq(a.description), "skill": a.skill, "mode": a.mode,
        "trigger_type": a.trigger_type, "schedule": dq(a.schedule), "source": dq(a.source),
        "task": task, "runner": a.runner, "external_system": a.external_system, "lands_in": plain(a.lands_in),
        "review_load": dq(a.review_load), "chosen_plan": a.chosen_plan,
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }
    with open(os.path.join(ROOT, "templates", "agents", "agent.yaml")) as fh:
        yaml_text = fill(fh.read(), values)
    if a.trigger_type == "poll":
        yaml_text = re.sub(r'^(\s+watermark:) ""', r'\1 data/agents/%s/state.json' % a.name, yaml_text, flags=re.M)
    if a.mode in ("hybrid", "deterministic") and not external:
        yaml_text = re.sub(r'^(entrypoint:) ""', r'\1 agents/%s/scripts/run.py' % a.name, yaml_text, flags=re.M)

    written = []
    os.makedirs(adir, exist_ok=True)
    path = os.path.join(adir, "agent.yaml")
    with open(path, "w") as fh:
        fh.write(yaml_text)
    written.append(path)

    if external:
        edir = os.path.join(adir, "external")
        os.makedirs(edir, exist_ok=True)
        ev = {"name": a.name, "skill": a.skill, "external_system": a.external_system}
        copies = [("INSTALL.md", os.path.join("external", "INSTALL.md"))]
        if a.external_system == "apps-script":
            copies.append((os.path.join("apps-script", "Code.gs"), os.path.join("external", "Code.gs")))
        for src, dst in copies:
            with open(os.path.join(ROOT, "templates", "agents", "external", src)) as fh:
                text = fill(fh.read(), ev)
            with open(os.path.join(adir, dst), "w") as fh:
                fh.write(text)
            written.append(os.path.join(adir, dst))
    elif a.mode in ("hybrid", "deterministic"):
        sdir = os.path.join(adir, "scripts")
        os.makedirs(sdir, exist_ok=True)
        with open(os.path.join(ROOT, "templates", "agents", "run.py")) as fh:
            run_text = fill(fh.read(), {"name": a.name, "skill": a.skill, "mode": a.mode})
        rpath = os.path.join(sdir, "run.py")
        with open(rpath, "w") as fh:
            fh.write(run_text)
        os.chmod(rpath, 0o755)
        written.append(rpath)

    left = [p for p in written if "{{" in open(p).read()]
    if left:
        print("error: placeholders left in " + ", ".join(left), file=sys.stderr)
        return 1
    plan = os.path.join(adir, "plan.md")
    for p in written:
        print("wrote " + os.path.relpath(p, ROOT))
    print("kept existing agents/%s/plan.md" % a.name if os.path.exists(plan)
          else "note: agents/%s/plan.md not found (the planner writes it)" % a.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
