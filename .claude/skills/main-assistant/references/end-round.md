# End round extras (main-assistant § 4b)

Read this only when a worker returned a `deliverables` line ending in `?`, or triage found an automation signal or an agent review flag. Both ride in the same single end-round `AskUserQuestion` call.

**Key deliverables.** Only for `deliverables` lines a worker ended with `?`
(unsure whether it is key): one more question in the same call, no
`[gate:]`, in `language` ("Register <title> as a key deliverable?"); several
go in one multi-select question. Options `Register` / `Skip`. Clear lines are
never asked about. `attended=false`: register none of the `?` lines and list
them under `Needs you:`.

**Automation offer** (`.claude/rules/agents.md` § Finding candidates). At most
ONE per request, for the item with the strongest signal (`trigger` beats
`repetition`; a trigger stated in the request beats the log), only for an item
that finished `ok` and only when `attended=true`. It is one more question in
the same call (its own call when nothing is pending), inside the limit of 4,
with no `[gate:]`. The text names the skill and the evidence ("ran 6 times in
30 days, mostly Mondays"); with confidence `repetition` it asks whether there
is a trigger. Options: `Build agent` / `Later` / `Never for this skill`.
- `Build agent`: after re-delegating any approved actions, invoke
  `/manage-agent` inline with `skill`, `trigger_hint` and `parent_task_id`;
  add its `task_id` to `delegated`.
- `Later` / `Never`: run `python3 .claude/skills/manage-agent/scripts/detect.py --mark <skill> <later|never>`
  and nothing else.
- No signal: no question.

The slot is shared with review flags of running agents (`detect.py` lines
with `"kind":"review"`, from triage). Order: a trigger stated in the request,
`failing`, a log `trigger` candidate, the other flags, `repetition`. A review
question names the agent and the evidence; options `Re-plan` / `Later` /
`Never for this flag`.
- `Re-plan`: invoke `/manage-agent` inline with `agent`, `flag`, `evidence`;
  add its `task_id` to `delegated`.
- `Later` / `Never`: `detect.py --mark agent:<name>:<flag> <later|never>`.
